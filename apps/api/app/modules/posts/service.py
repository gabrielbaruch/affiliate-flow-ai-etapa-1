import re
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.types import fold
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.auth.models import AdminUser
from app.modules.content.brief import build_brief
from app.modules.content.claims import Issue, find_issues
from app.modules.content.models import Content, ContentVersion
from app.modules.content.providers.templates import starter_caption
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.posts.models import PostDraft
from app.modules.posts.networks import NETWORKS, Network, published_text, text_length
from app.modules.posts.schemas import (
    PostCreate,
    PostStatus,
    PostUpdate,
    ReviewAction,
    ReviewRequest,
)
from app.modules.products.models import Product
from app.modules.products.service import get_active_product
from app.modules.video.jobs import file_available
from app.modules.video.models import Video, VideoJob
from app.modules.video.schemas import JobKind, JobStatus, VideoSpec
from app.modules.video.service import load_media, media_problems

URL_IN_TEXT = re.compile(r"https?://|\bwww\.", re.IGNORECASE)

# ação: (situações de onde ela parte, situação em que o rascunho fica)
TRANSITIONS = {
    ReviewAction.SUBMIT: (
        {PostStatus.DRAFT, PostStatus.CHANGES_REQUESTED},
        PostStatus.IN_REVIEW,
    ),
    ReviewAction.APPROVE: ({PostStatus.IN_REVIEW}, PostStatus.APPROVED),
    ReviewAction.REQUEST_CHANGES: ({PostStatus.IN_REVIEW}, PostStatus.CHANGES_REQUESTED),
    ReviewAction.REOPEN: ({PostStatus.IN_REVIEW, PostStatus.APPROVED}, PostStatus.DRAFT),
}


@dataclass(frozen=True)
class PostState:
    post: PostDraft
    text: str
    issues: list[Issue]
    problems: list[str]
    warnings: list[str]


# --- leitura ---


def list_posts(
    db: Session,
    *,
    q: str | None,
    network: Network | None,
    status: PostStatus | None,
    product_id: uuid.UUID | None,
    deleted: bool,
    page: int,
    page_size: int,
) -> tuple[list[PostDraft], int]:
    query = (
        select(PostDraft)
        .join(Product, Product.id == PostDraft.product_id)
        .where(
            PostDraft.deleted_at.is_not(None) if deleted else PostDraft.deleted_at.is_(None),
            Product.deleted_at.is_(None),
        )
    )
    if q:
        for word in fold(q).split():
            query = query.where(PostDraft.search_text.contains(word, autoescape=True))
    if network:
        query = query.where(PostDraft.network == network)
    if status:
        query = query.where(PostDraft.status == status)
    if product_id:
        query = query.where(PostDraft.product_id == product_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(PostDraft.product))
        .order_by(PostDraft.updated_at.desc(), PostDraft.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def _video_problems(db: Session, job: VideoJob | None) -> list[str]:
    if job is None:
        return ["Escolha o vídeo: um MP4 final deste produto."]
    if job.video.deleted_at is not None:
        return ["O vídeo escolhido foi excluído."]
    sent = job.video.origin == "upload"
    if not file_available(job):
        again = "Envie o vídeo" if sent else "Exporte o MP4"
        return [f"O arquivo do vídeo não está mais guardado. {again} de novo e escolha-o."]
    if sent:
        return []
    # A licença de uma mídia pode ter vencido depois que o MP4 foi gerado.
    spec = VideoSpec.model_validate(job.spec)
    return [f"Vídeo: {problem}" for problem in media_problems(spec, load_media(db, spec))]


def _link_problems(post: PostDraft) -> list[str]:
    if post.link is None:
        return ["Escolha o link de afiliado."]
    if post.link.deleted_at is not None:
        return ["O link de afiliado escolhido foi excluído."]
    if post.status == PostStatus.APPROVED and post.link.url != post.approved_link_url:
        return ["O link mudou depois da aprovação. Reabra o rascunho e revise de novo."]
    return []


def _find_issues(product: Product, caption: str, hashtags: list[str]) -> list[Issue]:
    # O título é interno e não é publicado, por isso não entra.
    return find_issues({"caption": caption}, hashtags, build_brief(product).facts)


def get_state(db: Session, post_id: uuid.UUID) -> PostState:
    """Devolve também rascunhos excluídos, para consulta e restauração."""
    post = db.scalar(
        select(PostDraft)
        .join(Product, Product.id == PostDraft.product_id)
        .where(PostDraft.id == post_id, Product.deleted_at.is_(None))
        .options(
            selectinload(PostDraft.product).joinedload(Product.category),
            selectinload(PostDraft.link),
            selectinload(PostDraft.video_job).selectinload(VideoJob.video),
        )
        .execution_options(populate_existing=True)
    )
    if post is None:
        raise NotFoundError("Rascunho não encontrado.")
    rules = NETWORKS[Network(post.network)]
    text = published_text(post.caption, post.hashtags)
    issues = _find_issues(post.product, post.caption, post.hashtags)

    problems = _video_problems(db, post.video_job) + _link_problems(post)
    if not post.caption:
        problems.append("Escreva a legenda.")
    if text_length(text) > rules.max_text:
        problems.append(
            f"Legenda e hashtags somam {text_length(text)} caracteres. O máximo é {rules.max_text}."
        )
    if issues and post.claims_confirmed_at is None:
        problems.append("Há textos com alertas. Corrija ou confirme que pode comprovar.")

    warnings = []
    if len(post.hashtags) > rules.advised_hashtags:
        warnings.append(
            f"São {len(post.hashtags)} hashtags. O {rules.label} pode aceitar só"
            f" {rules.advised_hashtags}: confira no aplicativo."
        )
    if URL_IN_TEXT.search(post.caption):
        warnings.append("Endereços na legenda costumam não ser clicáveis. Use o link do perfil.")
    return PostState(post, text, issues, problems, warnings)


# --- escrita ---


def _record(
    db: Session, actor: AdminUser, post: PostDraft, action: Action, changes: dict | None = None
) -> None:
    label = f"{NETWORKS[Network(post.network)].label}: {post.title}"
    record(
        db,
        actor,
        EntityType.POST_DRAFT,
        post.id,
        label,
        action,
        product_id=post.product_id,
        changes=changes,
    )


def _check_references(
    db: Session, product_id: uuid.UUID, job_id: uuid.UUID | None, link_id: uuid.UUID | None
) -> None:
    if job_id:
        found = db.scalar(
            select(VideoJob.id)
            .join(Video, Video.id == VideoJob.video_id)
            .where(
                VideoJob.id == job_id,
                VideoJob.kind == JobKind.EXPORT,
                VideoJob.status == JobStatus.SUCCEEDED,
                Video.product_id == product_id,
            )
        )
        if found is None:
            raise FieldError("video_job_id", "Escolha um MP4 final deste produto.")
    if link_id:
        found = db.scalar(
            select(AffiliateLink.id).where(
                AffiliateLink.id == link_id, AffiliateLink.product_id == product_id
            )
        )
        if found is None:
            raise FieldError("link_id", "Escolha um link deste produto.")


def _logged(db: Session, values: dict) -> dict:
    """Valores legíveis para o histórico, no lugar dos identificadores."""
    job = values["video_job_id"] and db.scalar(
        select(VideoJob)
        .where(VideoJob.id == values["video_job_id"])
        .options(selectinload(VideoJob.video))
    )
    link = values["link_id"] and db.get(AffiliateLink, values["link_id"])
    return {
        "title": values["title"],
        "caption": values["caption"],
        "hashtags": values["hashtags"],
        "video": f"{job.video.title}, versão {job.revision}" if job else None,
        "url": link.url if link else None,
    }


def _search_text(values: dict, product_name: str) -> str:
    parts = (values["title"], product_name, values["caption"], *values["hashtags"])
    return fold(" ".join(parts))


def _reject_repeated(db: Session, data: PostCreate) -> None:
    networks = db.scalars(
        select(PostDraft.network)
        .where(
            PostDraft.video_job_id == data.video_job_id,
            PostDraft.network.in_(data.networks),
            PostDraft.deleted_at.is_(None),
        )
        .distinct()
    )
    if labels := sorted(NETWORKS[Network(network)].label for network in networks):
        raise FieldError("allow_repeated", f"Este vídeo já tem rascunho para {' e '.join(labels)}.")


def _starter_text(
    db: Session, product_id: uuid.UUID, job_id: uuid.UUID | None
) -> tuple[str, list[str]]:
    """Legenda feita dos dados do produto, com o nome e o preço como o vídeo os usa."""
    product = db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(joinedload(Product.category))
        .execution_options(populate_existing=True)
    )
    brief = build_brief(product)
    job = db.get(VideoJob, job_id) if job_id else None
    studio = (db.get(Video, job.video_id).studio if job else None) or {}
    inputs = studio.get("inputs") or {}
    options = {
        "include_price": bool(inputs.get("include_price")),
        "index": job_id.int % 1000 if job_id else 0,
    }
    short = replace(brief, name=inputs.get("name") or brief.name)
    caption, hashtags = starter_caption(short, **options)
    if find_issues({"caption": caption}, hashtags, brief.facts):
        # O nome curto traz algo que o cadastro não sustenta: usa o do cadastro.
        caption, hashtags = starter_caption(brief, **options)
    return caption, hashtags


def create_posts(
    db: Session,
    actor: AdminUser,
    data: PostCreate,
    text: tuple[str, list[str]] | None = None,
) -> list[uuid.UUID]:
    """text: legenda e hashtags já escritas em outra tela, no lugar das do conteúdo."""
    product = get_active_product(db, data.product_id, lock=True)
    _check_references(db, product.id, data.video_job_id, data.link_id)
    version = None
    if data.content_id:
        version = db.scalar(
            select(ContentVersion)
            .join(
                Content,
                (Content.id == ContentVersion.content_id)
                & (Content.current_version == ContentVersion.number),
            )
            .where(
                Content.id == data.content_id,
                Content.product_id == product.id,
                Content.deleted_at.is_(None),
            )
        )
        if version is None:
            raise FieldError("content_id", "Conteúdo não encontrado neste produto.")
    if data.video_job_id and not data.allow_repeated:
        _reject_repeated(db, data)
    caption, hashtags = (version.caption, version.hashtags) if version else ("", [])
    if text:
        caption, hashtags = text
    elif version is None and data.write_caption:
        caption, hashtags = _starter_text(db, product.id, data.video_job_id)
    values = {
        "title": version.title if version else product.name,
        "video_job_id": data.video_job_id,
        "link_id": data.link_id,
        "caption": caption,
        "hashtags": hashtags,
    }
    created = []
    for network in sorted(data.networks):
        post = PostDraft(
            **values,
            id=uuid.uuid4(),
            product_id=product.id,
            network=network,
            content_id=data.content_id,
            status=PostStatus.DRAFT,
            revision=1,
            # O texto é o mesmo que o usuário já confirmou no conteúdo.
            claims_confirmed_at=version.claims_confirmed_at if version else None,
            search_text=_search_text(values, product.name),
        )
        db.add(post)
        db.flush()
        _record(db, actor, post, Action.CREATED, diff({}, _logged(db, values)))
        created.append(post.id)
    db.commit()
    return created


def lock_post(db: Session, post_id: uuid.UUID, *, deleted: bool = False) -> PostDraft:
    product_id = db.scalar(select(PostDraft.product_id).where(PostDraft.id == post_id))
    if product_id is None:
        raise NotFoundError("Rascunho não encontrado.")
    get_active_product(db, product_id, lock=True)
    post = db.scalar(select(PostDraft).where(PostDraft.id == post_id).with_for_update())
    if deleted and post.deleted_at is None:
        raise ConflictError("O rascunho não está excluído.")
    if not deleted and post.deleted_at is not None:
        raise NotFoundError("Rascunho não encontrado.")
    return post


def _check_revision(post: PostDraft, base_revision: int) -> None:
    if post.revision != base_revision:
        raise ConflictError(
            f"Este rascunho já está na versão {post.revision}. Recarregue a página."
        )


def _back_to_draft(post: PostDraft) -> None:
    post.status = PostStatus.DRAFT
    post.approved_at = None
    post.approved_link_url = None


def update_post(db: Session, actor: AdminUser, post_id: uuid.UUID, data: PostUpdate) -> None:
    post = lock_post(db, post_id)
    _check_revision(post, data.base_revision)
    _check_references(db, post.product_id, data.video_job_id, data.link_id)
    product = db.scalar(
        select(Product)
        .where(Product.id == post.product_id)
        .options(joinedload(Product.category))
        .execution_options(populate_existing=True)
    )
    issues = _find_issues(product, data.caption, data.hashtags)
    if issues and not data.claims_confirmed:
        found = [f"“{i.excerpt}”" if i.excerpt else "sem aviso de publicidade" for i in issues]
        raise FieldError(
            "claims_confirmed",
            f"O texto tem alertas: {', '.join(found[:5])}."
            " Corrija ou confirme que pode comprovar o que escreveu.",
        )
    values = data.model_dump(exclude={"base_revision", "claims_confirmed"})
    before = {field: getattr(post, field) for field in values}
    if values != before:
        changes = diff(_logged(db, before), _logged(db, values))
        # Qualquer mudança derruba a revisão: só se exporta o que foi aprovado.
        changes |= diff({"status": post.status}, {"status": PostStatus.DRAFT.value})
        for field, value in values.items():
            setattr(post, field, value)
        _back_to_draft(post)
        post.revision += 1
        post.search_text = _search_text(values, product.name)
        post.claims_confirmed_at = datetime.now(UTC) if issues else None
        _record(db, actor, post, Action.UPDATED, changes)
    elif issues and post.claims_confirmed_at is None:
        post.claims_confirmed_at = datetime.now(UTC)
    db.commit()


def review_post(db: Session, actor: AdminUser, post_id: uuid.UUID, data: ReviewRequest) -> None:
    post = lock_post(db, post_id)
    _check_revision(post, data.base_revision)
    allowed, target = TRANSITIONS[data.action]
    if post.status not in allowed:
        raise ConflictError("A situação do rascunho não permite esta ação. Recarregue a página.")
    if data.action is ReviewAction.REQUEST_CHANGES and not data.note:
        raise FieldError("note", "Diga o que precisa mudar.")
    if data.action in (ReviewAction.SUBMIT, ReviewAction.APPROVE):
        state = get_state(db, post_id)
        if state.problems:
            raise ConflictError(" ".join(state.problems))

    changes = diff({"status": post.status}, {"status": target.value})
    if data.note:
        changes["review_note"] = {"from": None, "to": data.note}
    if target is PostStatus.DRAFT:
        _back_to_draft(post)
    else:
        post.status = target
    if target is PostStatus.APPROVED:
        post.approved_at = datetime.now(UTC)
        post.approved_link_url = post.link.url
    if data.action is ReviewAction.REQUEST_CHANGES:
        post.review_note = data.note
    elif target is PostStatus.APPROVED:
        post.review_note = data.note or None
    _record(db, actor, post, Action.UPDATED, changes)
    db.commit()


def delete_post(db: Session, actor: AdminUser, post_id: uuid.UUID) -> None:
    post = lock_post(db, post_id)
    post.deleted_at = datetime.now(UTC)
    _record(db, actor, post, Action.DELETED)
    db.commit()


def restore_post(db: Session, actor: AdminUser, post_id: uuid.UUID) -> None:
    post = lock_post(db, post_id, deleted=True)
    post.deleted_at = None
    _record(db, actor, post, Action.RESTORED)
    db.commit()
