"""Estúdio: escolhe o que cabe no tempo, distribui as mídias e cria as versões."""

import uuid
from dataclasses import dataclass, field
from itertools import cycle

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, FieldError
from app.modules.auth.models import AdminUser
from app.modules.content.brief import build_brief
from app.modules.media.models import MediaAsset
from app.modules.products.models import Product
from app.modules.studio.capabilities import capabilities
from app.modules.studio.schemas import (
    DURATIONS,
    StudioAnalysis,
    StudioCreate,
    StudioInputs,
    StudioStyle,
    VoiceOut,
    VoiceStatus,
)
from app.modules.studio.styles import STYLES, Beat, Story, Style, hook, write
from app.modules.video import service as videos
from app.modules.video.models import Video
from app.modules.video.schemas import Scene, VideoSpec
from app.modules.video.speech import fit_to_voice
from app.modules.video.storyboard import fit_mode, reading_seconds
from app.modules.video.templates import TEMPLATES
from app.modules.voice.base import VoiceError
from app.modules.voice.registry import all_providers, all_voices

NAME_LIMIT = 60
MIN_EVIDENCE = 20
MAX_GROUP = 10
# Medidas da voz local na velocidade padrão, só para estimar antes de gerar a fala.
SPOKEN_CHARS = 14.5
SPEECH_PAUSE = 0.7
TYPICAL_SITUATION = 40
LABELS = "ABCDEFGHIJ"
MOVES = ("zoom_in", "pan_left", "detail", "zoom_out", "pan_right", "pan_up")
TRANSITIONS = ("slide_left", "zoom", "slide_up", "fade")


def suggest_name(name: str) -> str:
    """O começo do nome do anúncio, sem cortar palavra."""
    if len(name) <= NAME_LIMIT:
        return name
    return name[: NAME_LIMIT + 1].rsplit(" ", 1)[0][:NAME_LIMIT].rstrip(" ,.;:-/")


# --- análise ---


def voice_status() -> VoiceStatus:
    reasons = [provider.unavailable_reason() for provider in all_providers()]
    reason = None if None in reasons else reasons[0]
    return VoiceStatus(
        voices=[VoiceOut.model_validate(voice) for voice in all_voices()], unavailable_reason=reason
    )


def _style_problem(
    style: Style, features: int, clips: int, others: bool, priced: bool
) -> str | None:
    if features < style.min_features:
        return f"Cadastre ao menos {style.min_features} característica(s) no produto."
    if style.key in ("offer", "comparison") and not priced:
        return "Informe o preço: este estilo depende dele."
    if style.needs == "clip" and not clips:
        return "Envie um vídeo seu do produto na biblioteca de mídia."
    if style.needs == "compare" and not others:
        return "Cadastre outro produto para comparar."
    return None


def _estimates(style: Style, product: Product, voice: bool) -> dict[int, float]:
    """Quanto o vídeo deve durar em cada opção de tempo, com o que há no cadastro."""
    brief, name = build_brief(product), suggest_name(product.name)
    story = Story(brief, name, situation="x" * TYPICAL_SITUATION, other=brief, other_name=name)
    beats = write(style, story, 0)
    if voice:
        seconds = [
            max(1, SPEECH_PAUSE + len(beat.caption or beat.text) / SPOKEN_CHARS) for beat in beats
        ]
    else:
        seconds = [reading_seconds(beat.text, beat.caption) for beat in beats]
    return {
        target: round(sum(seconds[number] for number in _kept(seconds, beats, target)))
        for target in DURATIONS
    }


def analyze(db: Session, product_id: uuid.UUID) -> StudioAnalysis:
    product = videos.load_product(db, product_id)
    media = videos.usable_media(db, product.id)
    images = sum(item.kind == "image" for item in media)
    clips = len(media) - images
    features = len(product.features)
    others = db.scalar(
        select(Product.id)
        .where(Product.id != product.id, Product.deleted_at.is_(None), Product.price.is_not(None))
        .limit(1)
    )
    missing = []
    if features < 3:
        missing.append("Três ou mais características curtas: elas viram as falas e os destaques.")
    if images + clips < 3:
        missing.append("Três ou mais fotos ou vídeos: com poucas, as cenas se repetem.")
    if not clips:
        missing.append("Um vídeo curto do produto: é o que mais melhora o resultado.")
    voice = voice_status()
    return StudioAnalysis(
        suggested_name=suggest_name(product.name),
        features=features,
        images=images,
        clips=clips,
        missing=missing,
        styles=[
            StudioStyle(
                key=style.key,
                label=style.label,
                description=style.description,
                template=style.template,
                needs=style.needs,
                estimates=_estimates(style, product, voice=True),
                silent_estimates=_estimates(style, product, voice=False),
                unavailable_reason=_style_problem(
                    style, features, clips, bool(others), product.price is not None
                ),
            )
            for style in STYLES.values()
        ],
        durations=list(DURATIONS),
        voice=voice,
        capabilities=[vars(item) for item in capabilities(voice.unavailable_reason)],
    )


# --- montagem ---


@dataclass
class _Pool:
    """Entrega a próxima mídia de cada origem e avança dentro dos clipes repetidos."""

    media: dict[str, list[MediaAsset]]
    turn: int = 0
    _cycles: dict[str, cycle] = field(default_factory=dict)
    _used: dict[uuid.UUID, tuple[float, float]] = field(default_factory=dict)

    def take(self, source: str) -> MediaAsset | None:
        if source not in self._cycles:
            items = self.media.get(source) or self.media["product"] or [None]
            start = self.turn % len(items)
            self._cycles[source] = cycle(items[start:] + items[:start])
        return next(self._cycles[source])

    def clip_start(self, item: MediaAsset, seconds: float) -> float:
        """Continua de onde o clipe parou; perto do fim, usa o último trecho e recomeça."""
        last, start = self._used.get(item.id, (None, 0.0))
        latest = max(item.duration_ms / 1000 - seconds, 0)
        if start > latest:
            start = latest if last is None or latest - last > 0.5 else 0.0
        self._used[item.id] = (start, start + seconds)
        return round(start, 1)


def _kept(seconds: list[float], beats: list[Beat], target: int) -> list[int]:
    """Mantém o essencial e acrescenta o resto, por prioridade, enquanto couber no tempo."""
    kept = {number for number, beat in enumerate(beats) if beat.priority == 0}
    total = sum(seconds[number] for number in kept)
    for number in sorted(range(len(beats)), key=lambda n: beats[n].priority):
        if number not in kept and total + seconds[number] <= target:
            kept.add(number)
            total += seconds[number]
    return sorted(kept)


def _choose(spec: VideoSpec, beats: list[Beat], target: int) -> tuple[VideoSpec, list[Beat]]:
    order = _kept([scene.seconds for scene in spec.scenes], beats, target)
    scenes = [spec.scenes[number] for number in order]
    return spec.model_copy(update={"scenes": scenes}), [beats[number] for number in order]


def _assemble(data: StudioCreate, style: Style, story: Story, pool: _Pool, index: int) -> VideoSpec:
    beats = write(style, story, index)
    template = TEMPLATES[data.template or style.template]
    scenes = [
        Scene(
            text=beat.text,
            caption=beat.caption,
            seconds=reading_seconds(beat.text or "", beat.caption),
        )
        for beat in beats
    ]
    draft = VideoSpec(
        template=template.key,
        scenes=scenes[:1],
        voice=data.voice,
        voice_speed=data.voice_speed,
        caption_style="words",
        pace="dynamic",
        effects=True,
        simulation=style.key == "unboxing",
        # Ainda sem cortes, as cenas podem passar da duração máxima.
    ).model_copy(update={"scenes": scenes})
    spec, beats = _choose(fit_to_voice(draft, limit=False), beats, data.target_seconds)
    placed = []
    for number, (scene, beat) in enumerate(zip(spec.scenes, beats, strict=True)):
        item = pool.take(beat.source)
        changes = {
            "move": MOVES[(number + index) % len(MOVES)],
            "transition": TRANSITIONS[(number + index) % len(TRANSITIONS)] if number else "cut",
        }
        if item:
            changes |= {"media_id": item.id, "fit": fit_mode(item, template)}
            if item.kind == "video":
                changes["clip_start"] = pool.clip_start(item, scene.seconds)
        placed.append(scene.model_copy(update=changes))
    # Confere os limites do vídeo inteiro, que o rascunho ainda não respeitava.
    return VideoSpec.model_validate(
        spec.model_dump() | {"scenes": [s.model_dump() for s in placed]}
    )


def _sentence_start(text: str) -> str:
    return text[:1].upper() + text[1:]


def _story(db: Session, product: Product, inputs: StudioInputs) -> tuple[Story, Product | None]:
    other = None
    if inputs.compare_product_id:
        if inputs.compare_product_id == product.id:
            raise FieldError("compare_product_id", "Escolha um produto diferente para comparar.")
        other = videos.load_product(db, inputs.compare_product_id)
    return (
        Story(
            brief=build_brief(product),
            name=inputs.name,
            situation=_sentence_start(inputs.situation.rstrip(" .")),
            include_price=inputs.include_price,
            other=build_brief(other) if other else None,
            other_name=(inputs.compare_name or suggest_name(other.name)) if other else "",
        ),
        other,
    )


def _evidence(db: Session, inputs: StudioInputs) -> dict[str, list[MediaAsset]]:
    wanted = {"before": inputs.before_media_id, "after": inputs.after_media_id}
    if not all(wanted.values()) or wanted["before"] == wanted["after"]:
        raise FieldError("before_media_id", "Escolha a mídia de antes e a de depois.")
    if len(inputs.evidence_note) < MIN_EVIDENCE:
        raise FieldError("evidence_note", "Descreva quando e como o antes e depois foi registrado.")
    if not inputs.evidence_confirmed:
        raise FieldError("evidence_confirmed", "Confirme que o antes e depois é verdadeiro.")
    found = {}
    for moment, media_id in wanted.items():
        item = db.get(MediaAsset, media_id, populate_existing=True)
        if item is None or item.deleted_at is not None or item.kind not in ("image", "video"):
            raise FieldError(f"{moment}_media_id", "Mídia não encontrada.")
        if problem := videos.evidence_problem(item):
            raise FieldError(f"{moment}_media_id", problem)
        found[moment] = [item]
    return found


def create(db: Session, actor: AdminUser, data: StudioCreate) -> tuple[list[Video], list[float]]:
    style = STYLES[data.style]
    product = videos.load_product(db, data.product_id)
    if style.needs == "situation" and not data.inputs.situation:
        raise FieldError("situation", "Descreva a situação em uma frase.")
    if style.needs == "compare" and not data.inputs.compare_product_id:
        raise FieldError("compare_product_id", "Escolha o produto para comparar.")
    story, other = _story(db, product, data.inputs)
    media = {"product": videos.usable_media(db, product.id)}
    media["clip"] = [item for item in media["product"] if item.kind == "video"]
    if other:
        media["second"] = videos.usable_media(db, other.id)
    if style.needs == "evidence":
        media |= _evidence(db, data.inputs)
    priced = product.price is not None and (other is None or other.price is not None)
    problem = _style_problem(
        style, len(product.features), len(media["clip"]), other is not None, priced
    )
    if problem:
        raise FieldError("style", problem)

    try:
        specs = [
            _assemble(data, style, story, _Pool(media, turn=index), index)
            for index in range(data.versions)
        ]
    except VoiceError as exc:
        raise FieldError("voice", str(exc)) from exc
    # A voz leva alguns segundos: só agora o produto é travado.
    videos.load_product(db, product.id, lock=True)
    group = uuid.uuid4()
    studio = {
        "target_seconds": data.target_seconds,
        "inputs": data.inputs.model_dump(mode="json"),
    }
    created = [
        videos.insert_video(
            db,
            actor,
            product,
            f"{style.label}: {story.name}",
            spec,
            style=style.key,
            studio=studio,
            version_group=group,
            version_label=LABELS[index],
        )
        for index, spec in enumerate(specs)
    ]
    ids = [video.id for video in created]
    db.commit()
    saved = db.scalars(
        select(Video)
        .where(Video.id.in_(ids))
        .options(selectinload(Video.product))
        .order_by(Video.version_label)
    )
    return list(saved), [spec.seconds for spec in specs]


def add_version(db: Session, actor: AdminUser, video_id: uuid.UUID) -> uuid.UUID:
    """Copia o vídeo como está e troca só o gancho, para comparar um com o outro."""
    state = videos.get_state(db, video_id)
    source = state.video
    if source.deleted_at is not None:
        raise ConflictError("Restaure o vídeo antes de criar outra versão.")
    product = videos.load_product(db, source.product_id)
    saved = source.studio or {}
    inputs = StudioInputs.model_validate(
        saved.get("inputs") or {"name": suggest_name(product.name)}
    )
    style = STYLES.get(source.style or "", STYLES["curiosity"])
    story, _ = _story(db, product, inputs)

    def next_number() -> int:
        if source.version_group is None:
            return 1
        labels = db.scalars(
            select(Video.version_label).where(Video.version_group == source.version_group)
        )
        return max(LABELS.index(label) for label in labels) + 1

    number = next_number()
    if number >= MAX_GROUP:
        raise ConflictError(f"Este vídeo já tem {MAX_GROUP} versões.")
    current = state.spec.scenes[0].text
    offsets = range(number, number + len(style.hooks))
    beat = next(
        (b for b in (hook(style, story, n) for n in offsets) if b.text != current),
        hook(style, story, number),
    )
    first = state.spec.scenes[0].model_copy(update={"text": beat.text, "caption": beat.caption})
    spec = state.spec.model_copy(update={"scenes": [first, *state.spec.scenes[1:]]})
    if spec.voice is None:
        seconds = max(first.seconds, reading_seconds(first.text, first.caption))
        spec.scenes[0] = first.model_copy(update={"seconds": seconds})
    try:
        spec = VideoSpec.model_validate(fit_to_voice(spec).model_dump())
    except VoiceError as exc:
        raise ConflictError(str(exc)) from exc

    video = videos.lock_video(db, video_id)
    db.refresh(video)
    if next_number() != number:
        raise ConflictError("Outra versão foi criada ao mesmo tempo. Tente de novo.")
    if video.version_group is None:
        video.version_group, video.version_label = uuid.uuid4(), LABELS[0]
    created = videos.insert_video(
        db,
        actor,
        product,
        video.title,
        spec,
        content_id=video.content_id,
        style=video.style,
        studio=video.studio,
        version_group=video.version_group,
        version_label=LABELS[number],
    )
    db.commit()
    return created.id
