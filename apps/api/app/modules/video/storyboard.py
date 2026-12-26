"""Modo de produção com mídia local: monta as cenas com o que já está no sistema.

Usa só o texto do conteúdo salvo e as mídias do produto. Não escreve frases novas.
"""

import re
from itertools import cycle

from app.core.errors import FieldError
from app.modules.content.models import ContentVersion
from app.modules.media.models import MediaAsset
from app.modules.video.schemas import MAX_SCENES, MAX_SECONDS, Scene
from app.modules.video.templates import Template

SCENE_MARK = re.compile(r"^\s*\[[^\]\n]*\]\s*$", re.MULTILINE)
LABEL = re.compile(r"^\s*(visual|narração|texto na tela)\s*:\s*", re.IGNORECASE)
TEXT_LIMIT, CAPTION_LIMIT = 120, 280
# Ritmo confortável de leitura de legendas.
CHARS_PER_SECOND = 14
MAX_CROP = 1.6


def _clean(text: str) -> str:
    return " ".join(text.split())


def _split(text: str, limit: int) -> list[str]:
    """Quebra no fim das frases e, se uma frase for longa demais, entre palavras."""
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", _clean(text)):
        pieces = [sentence] if len(sentence) <= limit else sentence.split()
        for piece in pieces:
            while len(piece) > limit:
                parts += [current] if current else []
                current, piece = piece[:limit], piece[limit:]
            candidate = f"{current} {piece}".strip()
            if len(candidate) > limit:
                parts.append(current)
                candidate = piece
            current = candidate
    return [part for part in (*parts, current) if part]


def _blocks(script: str) -> list[tuple[str, str]]:
    """(texto na tela, legenda) de cada cena do roteiro. As indicações visuais ficam de fora."""
    marked = SCENE_MARK.search(script) is not None
    chunks = SCENE_MARK.split(script) if marked else re.split(r"\n\s*\n", script)
    blocks = []
    for chunk in chunks:
        lines = [line for line in chunk.splitlines() if line.strip()]
        labeled = [(match[1].lower(), line[match.end() :]) for line in lines
                   if (match := LABEL.match(line))]  # fmt: skip
        if labeled:
            screen = " ".join(text for label, text in labeled if label == "texto na tela")
            speech = " ".join(text for label, text in labeled if label == "narração")
        else:
            screen, speech = "", " ".join(lines)
        if screen.strip() or speech.strip():
            blocks.append((_clean(screen), _clean(speech)))
    return blocks


def _without(text: str, part: str) -> str:
    return _clean(text.replace(part, " ", 1)) if part else text


def _texts(content: ContentVersion) -> list[tuple[str, str]]:
    hook, cta = _clean(content.hook), _clean(content.cta)
    blocks = _blocks(content.script)
    # Gancho e CTA vão para a tela; a legenda da mesma cena não os repete.
    if hook:
        if blocks and hook in " ".join(blocks[0]):
            screen, speech = blocks[0]
            blocks[0] = (hook, _clean(f"{_without(screen, hook)} {_without(speech, hook)}"))
        else:
            blocks.insert(0, (hook, ""))
    if cta:
        if len(blocks) > 1 and cta in " ".join(blocks[-1]):
            screen, speech = blocks[-1]
            blocks[-1] = (cta, _clean(f"{_without(screen, cta)} {_without(speech, cta)}"))
        else:
            blocks.append((cta, ""))

    texts = []
    for screen, speech in blocks:
        if len(screen) > TEXT_LIMIT:
            screen, speech = "", _clean(f"{screen} {speech}")
        captions = _split(speech, CAPTION_LIMIT) or [""]
        texts += [(screen, captions[0]), *(("", caption) for caption in captions[1:])]
    return texts


def reading_seconds(text: str, caption: str) -> float:
    wanted = 1 + len(text + caption) / CHARS_PER_SECOND
    return min(max(round(wanted * 2) / 2, 3), 30)


def fit_mode(media: MediaAsset, template: Template) -> str:
    """Preenche a moldura, a menos que isso corte demais a mídia."""
    if not media.width or not media.height:
        return "cover"
    _, _, width, height = template.frame
    ratio = (media.width / media.height) / (width / height)
    return "cover" if max(ratio, 1 / ratio) <= MAX_CROP else "contain"


def build_scenes(
    product_name: str,
    content: ContentVersion | None,
    media: list[MediaAsset],
    template: Template,
) -> list[Scene]:
    if content:
        texts = _texts(content)
    else:
        texts = [(product_name if len(product_name) <= TEXT_LIMIT else "", "")]
        texts += [("", "")] * min(len(media) - 1, MAX_SCENES - 1)
    if not texts:
        texts = [("", "")]
    seconds = [reading_seconds(*pair) for pair in texts]
    if len(texts) > MAX_SCENES or sum(seconds) > MAX_SECONDS:
        raise FieldError(
            "content_id", "O roteiro é longo demais para um vídeo de até 3 minutos. Encurte-o."
        )
    pool = cycle(media or [None])
    scenes = []
    for (text, caption), duration in zip(texts, seconds, strict=True):
        item = next(pool)
        scenes.append(
            Scene(
                media_id=item.id if item else None,
                seconds=duration,
                text=text,
                caption=caption,
                fit=fit_mode(item, template) if item else "cover",
            )
        )
    return scenes
