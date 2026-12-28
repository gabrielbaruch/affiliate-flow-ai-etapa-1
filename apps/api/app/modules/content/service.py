import logging
import uuid
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import ConflictError, FieldError, NotFoundError, ProviderError
from app.core.types import fold
from app.modules.auth.models import AdminUser
from app.modules.content.brief import Brief, build_brief
from app.modules.content.claims import Issue, find_issues
from app.modules.content.models import Content, ContentVersion
from app.modules.content.providers.base import GenerationRequest, Tone
from app.modules.content.providers.registry import all_providers, get_provider
from app.modules.content.schemas import (
    ContentCreate,
    ContentFields,
    DraftRequest,
    ProviderOut,
    VersionCreate,
)
from app.modules.history.service import Action, EntityType, record
from app.modules.products.models import Product
from app.modules.products.service import get_active_product

logger = logging.getLogger(__name__)
FIELDS = tuple(ContentFields.model_fields)


# --- geração (nada é gravado) ---


def _brief(db: Session, product_id: uuid.UUID) -> Brief:
    get_active_product(db, product_id)
    product = db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(joinedload(Product.category))
        .execution_options(populate_existing=True)
    )
    return build_brief(product)


def review(brief: Brief, fields: ContentFields) -> list[Issue]:
    return find_issues(fields.texts, fields.hashtags, brief.facts)


def review_for_product(db: Session, product_id: uuid.UUID, fields: ContentFields) -> list[Issue]:
    return review(_brief(db, product_id), fields)


def list_options(db: Session, product_id: uuid.UUID) -> list[ProviderOut]:
    brief = _brief(db, product_id)
    return [
        ProviderOut.model_validate(
            {"key": provider.key, "label": provider.label, "models": provider.models(brief)},
            from_attributes=True,
        )
        for provider in all_providers()
    ]


def generate_drafts(
    db: Session, product_id: uuid.UUID, request: DraftRequest
) -> list[ContentFields]:
    brief = _brief(db, product_id)
    provider = get_provider(request.provider)
    model = next((m for m in provider.models(brief) if m.key == request.model), None)
    if model is None:
        raise FieldError("model", "Modelo não encontrado.")
    if model.unavailable_reason:
        raise FieldError("model", model.unavailable_reason)

    generation = GenerationRequest(
        model=request.model,
        tone=Tone(request.tone),
        include_price=request.include_price,
        count=request.count,
        offset=request.offset,
    )
    try:
        drafts = provider.generate(brief, generation)
    except ValidationError as exc:
        logger.error("provedor_resposta_invalida provedor=%s", provider.key)
        raise ProviderError("O provedor devolveu um texto fora do formato.") from exc
    # Vale para qualquer provedor: texto com alegação sem apoio nos fatos não chega à tela.
    accepted = [draft for draft in drafts[: request.count] if not review(brief, draft)]
    if len(accepted) < len(drafts):
        logger.warning(
            "textos_descartados provedor=%s total=%d", provider.key, len(drafts) - len(accepted)
        )
    if not accepted:
        raise ProviderError(
            "Nenhum texto gerado passou na verificação de alegações."
            " Tente outro modelo ou escreva manualmente."
        )
    return accepted


# --- leitura ---


def list_contents(
    db: Session,
    *,
    q: str | None,
    product_id: uuid.UUID | None,
    deleted: bool,
    page: int,
    page_size: int,
) -> tuple[list[Content], int]:
    query = (
        select(Content)
        .join(Product, Product.id == Content.product_id)
        .where(
            Content.deleted_at.is_not(None) if deleted else Content.deleted_at.is_(None),
            Product.deleted_at.is_(None),
        )
    )
    if q:
        for word in fold(q).split():
            query = query.where(Content.search_text.contains(word, autoescape=True))
    if product_id:
        query = query.where(Content.product_id == product_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(Content.product))
        .order_by(Content.updated_at.desc(), Content.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def get_content(db: Session, content_id: uuid.UUID) -> tuple[Content, list[Issue]]:
    """Devolve também conteúdos excluídos, para consulta e restauração."""
    content = db.scalar(
        select(Content)
        .join(Product, Product.id == Content.product_id)
        .where(Content.id == content_id, Product.deleted_at.is_(None))
        .options(
            selectinload(Content.product).joinedload(Product.category),
            selectinload(Content.current),
        )
        .execution_options(populate_existing=True)
    )
    if content is None:
        raise NotFoundError("Conteúdo não encontrado.")
    fields = ContentFields.model_validate(content.current)
    return content, review(build_brief(content.product), fields)


def list_versions(db: Session, content_id: uuid.UUID) -> list[ContentVersion]:
    get_content(db, content_id)
    return list(
        db.scalars(
            select(ContentVersion)
            .where(ContentVersion.content_id == content_id)
            .order_by(ContentVersion.number.desc())
        )
    )


# --- escrita ---


def _lock_content(db: Session, content_id: uuid.UUID, *, deleted: bool = False) -> Content:
    product_id = db.scalar(select(Content.product_id).where(Content.id == content_id))
    if product_id is None:
        raise NotFoundError("Conteúdo não encontrado.")
    get_active_product(db, product_id, lock=True)
    content = db.scalar(select(Content).where(Content.id == content_id).with_for_update())
    if deleted and content.deleted_at is None:
        raise ConflictError("O conteúdo não está excluído.")
    if not deleted and content.deleted_at is not None:
        raise NotFoundError("Conteúdo não encontrado.")
    return content


def _check_base_version(content: Content, base_version: int) -> None:
    if content.current_version != base_version:
        raise ConflictError(
            f"Este conteúdo já está na versão {content.current_version}."
            " Recarregue a página antes de salvar."
        )


def _confirmation(db: Session, product_id: uuid.UUID, data, confirmed: bool) -> datetime | None:
    if not review_for_product(db, product_id, data):
        return None
    if not confirmed:
        raise FieldError(
            "claims_confirmed",
            "O texto tem alertas. Corrija ou confirme que pode comprovar o que escreveu.",
        )
    return datetime.now(UTC)


def _values(source: ContentFields | ContentVersion) -> dict:
    return {field: getattr(source, field) for field in FIELDS}


def _search_text(values: dict) -> str:
    return fold(" ".join((values["title"], values["hook"], values["caption"], *values["hashtags"])))


def _record(
    db: Session,
    actor: AdminUser,
    content: Content,
    action: Action,
    versions: tuple[int | None, int] | None = None,
) -> None:
    changes = {}
    if versions:
        before, after = versions
        changes = {"version": {"from": str(before) if before else None, "to": str(after)}}
    record(
        db,
        actor,
        EntityType.CONTENT,
        content.id,
        content.title,
        action,
        product_id=content.product_id,
        changes=changes,
    )


def create_content(db: Session, actor: AdminUser, data: ContentCreate) -> uuid.UUID:
    product = get_active_product(db, data.product_id, lock=True)
    if data.provider:
        get_provider(data.provider)
    confirmed_at = _confirmation(db, product.id, data, data.claims_confirmed)
    values = _values(data)
    content = Content(
        id=uuid.uuid4(),
        product_id=product.id,
        title=data.title,
        current_version=1,
        search_text=_search_text(values),
    )
    db.add(content)
    db.flush()
    db.add(
        ContentVersion(
            **values,
            content_id=content.id,
            number=1,
            origin="generated" if data.provider else "manual",
            provider=data.provider,
            model=data.model if data.provider else None,
            claims_confirmed_at=confirmed_at,
        )
    )
    _record(db, actor, content, Action.CREATED, (None, 1))
    db.commit()
    return content.id


def _add_version(
    db: Session, actor: AdminUser, content: Content, values: dict, **details: object
) -> None:
    previous = content.current_version
    content.current_version = previous + 1
    content.title = values["title"]
    content.search_text = _search_text(values)
    db.add(
        ContentVersion(**values, **details, content_id=content.id, number=content.current_version)
    )
    _record(db, actor, content, Action.UPDATED, (previous, content.current_version))


def _get_version(db: Session, content_id: uuid.UUID, number: int) -> ContentVersion:
    version = db.scalar(
        select(ContentVersion).where(
            ContentVersion.content_id == content_id, ContentVersion.number == number
        )
    )
    if version is None:
        raise NotFoundError("Versão não encontrada.")
    return version


def save_version(db: Session, actor: AdminUser, content_id: uuid.UUID, data: VersionCreate) -> None:
    content = _lock_content(db, content_id)
    _check_base_version(content, data.base_version)
    values = _values(data)
    # Salvar sem mudar nada não cria versão.
    if values != _values(_get_version(db, content_id, content.current_version)):
        confirmed_at = _confirmation(db, content.product_id, data, data.claims_confirmed)
        _add_version(db, actor, content, values, origin="manual", claims_confirmed_at=confirmed_at)
    db.commit()


def renew_generated(
    db: Session,
    actor: AdminUser,
    content_id: uuid.UUID,
    fields: ContentFields,
    provider: str,
    model: str,
) -> None:
    """Outra geração do mesmo texto. As versões anteriores, editadas ou não, ficam guardadas."""
    content = _lock_content(db, content_id)
    values = _values(fields)
    if values != _values(_get_version(db, content_id, content.current_version)):
        _add_version(db, actor, content, values, origin="generated", provider=provider, model=model)
    db.commit()


def restore_version(
    db: Session, actor: AdminUser, content_id: uuid.UUID, number: int, base_version: int
) -> None:
    """Cria uma versão nova com o texto da antiga; nenhuma versão é apagada."""
    content = _lock_content(db, content_id)
    _check_base_version(content, base_version)
    version = _get_version(db, content_id, number)
    if number == content.current_version:
        raise ConflictError("Esta já é a versão atual.")
    _add_version(
        db,
        actor,
        content,
        _values(version),
        origin="restored",
        restored_from=number,
        provider=version.provider,
        model=version.model,
        claims_confirmed_at=version.claims_confirmed_at,
    )
    db.commit()


def delete_content(db: Session, actor: AdminUser, content_id: uuid.UUID) -> None:
    content = _lock_content(db, content_id)
    content.deleted_at = datetime.now(UTC)
    _record(db, actor, content, Action.DELETED)
    db.commit()


def restore_content(db: Session, actor: AdminUser, content_id: uuid.UUID) -> None:
    content = _lock_content(db, content_id, deleted=True)
    content.deleted_at = None
    _record(db, actor, content, Action.RESTORED)
    db.commit()
