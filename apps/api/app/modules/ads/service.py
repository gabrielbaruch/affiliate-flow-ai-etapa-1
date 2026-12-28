"""Do link ao anúncio: cadastra o produto, analisa, escreve os textos e monta com as fotos."""

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.errors import FieldError, ProviderError
from app.core.types import fold
from app.modules.ads import reading, script
from app.modules.ads.analysis import Insight, build_insight, suggestions
from app.modules.ads.knowledge import find_niche
from app.modules.ads.schemas import (
    DURATIONS,
    AdRequest,
    AdStart,
    AdText,
    Analysis,
    Finding,
    MontageRequest,
)
from app.modules.affiliate_links import service as links
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.affiliate_links.schemas import AffiliateLinkCreate
from app.modules.auth.models import AdminUser
from app.modules.categories.models import Category
from app.modules.content import service as contents
from app.modules.content.brief import build_brief
from app.modules.content.models import Content, ContentVersion
from app.modules.content.schemas import ContentCreate, ContentFields
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.platforms.rules import (
    InvalidUrlError,
    Platform,
    opaque_link,
    recognize_url,
    validate_affiliate_url,
)
from app.modules.products import service as products
from app.modules.products.models import Product
from app.modules.products.schemas import FieldSource, ProductCreate, ProductUpdate
from app.modules.video import service as videos
from app.modules.video.schemas import MAX_SCENES, Scene, VideoSpec
from app.modules.video.speech import fit_to_voice
from app.modules.video.storyboard import fit_mode
from app.modules.video.templates import TEMPLATES
from app.modules.voice.base import VoiceError

DESCRIPTION = "ad_description"
COMMERCIAL = "ad_commercial_"
CONFLICTS = products.CONFLICTS | links.CONFLICTS
MONTAGE_TEMPLATE = "fullscreen"
MOVES = ("zoom_in", "pan_left", "detail", "zoom_out", "pan_right", "pan_up")
TRANSITIONS = ("slide_left", "zoom", "slide_up", "fade")
MIN_FILLER = 1.0


# --- cadastro ---


def _identify(url: str) -> tuple[Platform, str, bool]:
    """(loja, código, se o link diz qual é o anúncio). O link curto vira o próprio código."""
    try:
        if platform := opaque_link(url):
            return platform, f"link/{hashlib.sha256(url.encode()).hexdigest()[:24]}", False
        found = recognize_url(url)
    except InvalidUrlError as exc:
        raise FieldError("link", str(exc)) from exc
    return found.platform, found.external_id, True


def _is_affiliate(platform: Platform, url: str) -> bool:
    try:
        validate_affiliate_url(platform, url)
    except InvalidUrlError:
        return False
    return True


def _existing(
    db: Session, platform: Platform, external_id: str, affiliate_url: str | None
) -> uuid.UUID | None:
    product_id = db.scalar(
        select(Product.id).where(
            Product.platform == platform,
            Product.external_id == external_id,
            Product.deleted_at.is_(None),
        )
    )
    if product_id or not affiliate_url:
        return product_id
    # O link de afiliado sozinho não diz o produto, mas pode já estar ligado a um.
    return db.scalar(
        select(Product.id)
        .join(AffiliateLink, AffiliateLink.product_id == Product.id)
        .where(
            AffiliateLink.url == affiliate_url,
            AffiliateLink.deleted_at.is_(None),
            Product.deleted_at.is_(None),
        )
    )


def _category_id(db: Session, actor: AdminUser, name: str) -> uuid.UUID | None:
    label = find_niche(name).label
    if not label:
        return None
    found = db.scalar(
        select(Category.id).where(Category.name_key == fold(label), Category.deleted_at.is_(None))
    )
    if found:
        return found
    category = Category(id=uuid.uuid4(), name=label, name_key=fold(label))
    db.add(category)
    db.flush()
    changes = diff({}, {"name": label})
    record(db, actor, EntityType.CATEGORY, category.id, label, Action.CREATED, changes=changes)
    return category.id


def _add_link(db: Session, actor: AdminUser, product: Product, url: str, confirmed: bool) -> None:
    if not _is_affiliate(Platform(product.platform), url):
        raise FieldError(
            "affiliate_url", "Não parece um link de afiliado da mesma loja do produto."
        )
    if not confirmed:
        raise FieldError(
            "official_confirmed", "Marque que você gerou este link no programa oficial da loja."
        )
    links.add_link(db, actor, product, AffiliateLinkCreate(url=url, official_confirmed=True))


def _complete(
    db: Session, actor: AdminUser, product_id: uuid.UUID, data: AdStart, url: str | None
) -> None:
    """Acrescenta ao produto já cadastrado só o que faltava. Nada do que existe é trocado."""
    product = products.get_product(db, product_id)
    features = reading.features_from_text(data.note)
    values = {}
    if features and not product.features:
        values["features"] = features
    field, limit = ("description", 5000) if features else ("notes", 2000)
    if data.note and not getattr(product, field):
        values[field] = data.note[:limit]
    if url and all(link.url != url for link in product.links):
        locked = products.get_active_product(db, product_id, lock=True)
        _add_link(db, actor, locked, url, data.official_confirmed)
        commit_or_conflict(db, CONFLICTS)
    if values:
        products.update_product(db, actor, product_id, ProductUpdate(**values))


def start(db: Session, actor: AdminUser, data: AdStart) -> tuple[Product, bool]:
    link, affiliate_url = data.link, data.affiliate_url or None
    platform, external_id, known = _identify(link)
    if not known and affiliate_url and not _is_affiliate(platform, affiliate_url):
        # Os dois campos foram preenchidos trocados.
        link, affiliate_url = affiliate_url, link
        platform, external_id, known = _identify(link)
    if not known and not affiliate_url and _is_affiliate(platform, link):
        affiliate_url = link
    product_id = _existing(db, platform, external_id, affiliate_url)
    if product_id:
        _complete(db, actor, product_id, data, affiliate_url)
        return products.get_product(db, product_id), False

    from_url = reading.name_from_url(link) if known else None
    name = data.name or from_url
    if name is None:
        raise FieldError(
            "name",
            "Este link não traz o nome do produto, e o sistema não abre a página da loja."
            " Escreva só o nome para continuar.",
        )
    copied = reading.features_from_text(data.note)
    features = list(dict.fromkeys([*reading.features_from_name(name), *copied]))
    now = datetime.now(UTC)
    link_check = products.new_check(FieldSource.LINK, now)
    checks = {"category": products.new_check(FieldSource.SUGGESTION, now)}
    if not data.name:
        checks["name"] = link_check
        if not copied:
            checks["features"] = link_check
    product = products.add_product(
        db,
        actor,
        ProductCreate(
            name=name,
            platform=platform,
            product_url=link,
            category_id=_category_id(db, actor, name),
            features=features[: reading.MAX_FEATURES],
            # Só vira característica o que veio em lista; frase solta fica como observação interna.
            description=data.note if copied else None,
            notes=None if copied else data.note[:2000],
        ),
        checks=checks,
        external_id=None if known else external_id,
    )
    if affiliate_url:
        _add_link(db, actor, product, affiliate_url, data.official_confirmed)
    commit_or_conflict(db, CONFLICTS)
    return products.get_product(db, product.id), True


# --- análise ---


def _insight(db: Session, product_id: uuid.UUID) -> tuple[Product, Insight]:
    product = videos.load_product(db, product_id)
    return product, build_insight(build_brief(product))


def analyze(db: Session, product_id: uuid.UUID) -> Analysis:
    _, insight = _insight(db, product_id)
    product = products.get_product(db, product_id)
    brief = insight.brief
    origin = product.field_checks.get("category", {}).get("source")
    category_confirmed = brief.category is not None and origin != FieldSource.SUGGESTION
    code = product.external_id
    facts = (
        ("name", "Nome no anúncio", [brief.name]),
        ("platform", "Loja", [brief.platform_name]),
        ("code", "Código do anúncio", [] if code.startswith("link/") else [code]),
        ("category", "Categoria", [brief.category] if category_confirmed else []),
        ("features", "Características", list(brief.features)),
        ("price", "Preço informado", [brief.price] if brief.price else []),
    )
    media = videos.usable_media(db, product_id)
    missing = []
    if len(brief.features) < 3:
        missing.append(
            "Características: copie do anúncio ao menos três. São elas que dão argumento ao texto."
        )
    if not media:
        missing.append("Fotos do produto: servem de referência para as cenas e para a montagem.")
    return Analysis(
        product_id=product_id,
        commercial_name=insight.name,
        confirmed=[Finding(key=k, label=label, items=v) for k, label, v in facts if v],
        suggested=[
            Finding(key=k, label=label, items=v)
            for k, label, v in suggestions(insight, confirmed_category=category_confirmed)
        ],
        missing=missing,
        images=len(media),
    )


# --- textos ---


def _models(kind: str) -> dict[str, int | None]:
    if kind == "description":
        return {DESCRIPTION: None}
    return {f"{COMMERCIAL}{seconds}": seconds for seconds in DURATIONS}


def _find(db: Session, product_id: uuid.UUID, model: str) -> uuid.UUID | None:
    """O texto mais recente deste tipo, mesmo que já tenha sido editado."""
    return db.scalar(
        select(Content.id)
        .join(ContentVersion, ContentVersion.content_id == Content.id)
        .where(
            Content.product_id == product_id,
            Content.deleted_at.is_(None),
            ContentVersion.model == model,
        )
        .order_by(Content.created_at.desc(), Content.id)
        .limit(1)
    )


def _text(db: Session, content_id: uuid.UUID, kind: str, seconds: int | None) -> AdText:
    content, _ = contents.get_content(db, content_id)
    fields = ContentFields.model_validate(content.current).model_dump()
    return AdText(
        **fields,
        content_id=content_id,
        kind=kind,
        seconds=seconds,
        version=content.current_version,
    )


def list_texts(db: Session, product_id: uuid.UUID) -> list[AdText]:
    products.get_active_product(db, product_id)
    return [
        _text(db, content_id, kind, seconds)
        for kind in ("description", "commercial")
        for model, seconds in _models(kind).items()
        if (content_id := _find(db, product_id, model))
    ]


def write(db: Session, actor: AdminUser, product_id: uuid.UUID, data: AdRequest) -> list[AdText]:
    """Grava cada texto. Pedir de novo cria outra versão; a anterior continua no histórico."""
    _, insight = _insight(db, product_id)
    prepared = []
    for model, seconds in _models(data.kind).items():
        fields = (
            script.commercial(insight, seconds, data.variant)
            if seconds
            else script.description(insight, data.variant)
        )
        if contents.review(insight.brief, fields):
            raise ProviderError(
                "O texto não passou na verificação de alegações. Confira o nome e as"
                " características do produto e tente de novo."
            )
        prepared.append((model, seconds, fields))
    written = []
    for model, seconds, fields in prepared:
        content_id = _find(db, product_id, model)
        if content_id is None:
            content_id = contents.create_content(
                db,
                actor,
                ContentCreate(
                    **fields.model_dump(),
                    product_id=product_id,
                    provider="templates",
                    model=model,
                ),
            )
        else:
            contents.renew_generated(db, actor, content_id, fields, "templates", model)
        written.append(_text(db, content_id, data.kind, seconds))
    return written


# --- montagem com as fotos ---


def _with_fillers(scenes: list[Scene], planned: list[int]) -> list[Scene]:
    """A voz define a cena falada; o que sobra do tempo planejado vira imagem sem fala.

    Uma fala mais longa que o previsto é descontada das pausas seguintes.
    """
    placed: list[Scene] = []
    room, spare = MAX_SCENES - len(scenes), 0.0
    for scene, seconds in zip(scenes, planned, strict=True):
        if scene.spoken:
            placed.append(scene)
            spare = round(spare + seconds - scene.seconds, 1)
            if spare >= MIN_FILLER and room:
                placed.append(Scene(seconds=spare))
                room, spare = room - 1, 0.0
        else:
            length = min(max(round(seconds + spare, 1), MIN_FILLER), 30)
            placed.append(scene.model_copy(update={"seconds": length}))
            spare = round(spare + seconds - length, 1)
    silent = [number for number, scene in enumerate(placed) if not scene.spoken]
    if spare and silent:
        last = placed[silent[-1]]
        length = min(max(round(last.seconds + spare, 1), MIN_FILLER), 30)
        placed[silent[-1]] = last.model_copy(update={"seconds": length})
    return placed


def montage(
    db: Session, actor: AdminUser, product_id: uuid.UUID, data: MontageRequest
) -> tuple[uuid.UUID, float]:
    """Vídeo simples com as fotos e os clipes enviados, no tempo do roteiro escolhido."""
    product, insight = _insight(db, product_id)
    media = videos.usable_media(db, product_id)
    if not media:
        raise FieldError("media_id", "Envie ao menos uma foto do produto para montar.")
    content, _ = contents.get_content(db, data.content_id)
    blocks = script.read_scenes(content.current.script)
    if content.product_id != product_id or content.deleted_at or not blocks:
        raise FieldError("content_id", "Escolha um roteiro de comercial deste produto.")
    if len(blocks) > MAX_SCENES:
        raise FieldError("content_id", f"O roteiro passa de {MAX_SCENES} cenas.")
    planned = [seconds for seconds, _, _ in blocks]
    draft = VideoSpec(
        template=MONTAGE_TEMPLATE,
        scenes=[
            Scene(
                text=screen[:120],
                caption=speech[:400],
                seconds=seconds,
            )
            for seconds, screen, speech in blocks
        ],
        voice=data.voice,
        voice_speed=105,
        caption_style="words",
        pace="dynamic",
        effects=True,
    )
    try:
        fitted = fit_to_voice(draft)
    except VoiceError as exc:
        raise FieldError("voice", str(exc)) from exc
    template, scenes = TEMPLATES[MONTAGE_TEMPLATE], []
    for number, scene in enumerate(_with_fillers(fitted.scenes, planned)):
        item = media[number % len(media)]
        scenes.append(
            scene.model_copy(
                update={
                    "media_id": item.id,
                    "fit": fit_mode(item, template),
                    "move": MOVES[number % len(MOVES)],
                    "transition": TRANSITIONS[number % len(TRANSITIONS)] if number else "cut",
                }
            )
        )
    spec = VideoSpec.model_validate(
        fitted.model_dump() | {"scenes": [scene.model_dump() for scene in scenes]}
    )
    products.get_active_product(db, product_id, lock=True)
    target = sum(planned)
    video = videos.insert_video(
        db,
        actor,
        product,
        f"Montagem com fotos: {insight.name}",
        spec,
        content_id=content.id,
        claims_confirmed_at=content.current.claims_confirmed_at,
        studio={"target_seconds": target, "inputs": {"name": insight.name}},
    )
    db.commit()
    return video.id, spec.seconds
