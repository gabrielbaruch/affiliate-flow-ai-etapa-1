"""Textos, legendas e imagens preparados com Pillow, para o FFmpeg só sobrepor."""

import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.modules.video.templates import HEIGHT, WIDTH, Box, Template

FONTS = Path(__file__).parent / "fonts"
BOLD, SEMIBOLD = "Inter-Bold.ttf", "Inter-SemiBold.ttf"
TEXT_SIZES = range(92, 35, -4)
CAPTION_SIZE = 52
CAPTION_LINES = 3
LINE_HEIGHT = 1.22
CAPTION_PADDING = 28
SHADE_HEIGHT = 960
DISCLOSURE, SIMULATION = "Publicidade", "Simulação"
WORDS_SIZE = 78
WORDS_LINES = 2
WORDS_CHARS = 26
WORDS_HEIGHT = 420
STROKE = 7
LABEL_PADDING = 26


@lru_cache
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    # Basic: o mesmo desenho em qualquer computador, sem depender de biblioteca do sistema.
    return ImageFont.truetype(FONTS / name, size, layout_engine=ImageFont.Layout.BASIC)


@lru_cache(maxsize=2048)
def _drawable(char: str, name: str = BOLD) -> bool:
    if char.isspace():
        return True
    font = _font(name, 40)
    missing = font.getmask("\U0010ffff")
    glyph = font.getmask(char)
    return (glyph.size, bytes(glyph)) != (missing.size, bytes(missing))


def _title_font(template: Template, text: str) -> str:
    """Fonte do modelo ou, se faltar alguma letra nela, a Inter."""
    complete = all(_drawable(char, template.title_font) for char in text)
    return template.title_font if complete else BOLD


def drawable_text(text: str) -> str:
    """Tira o que a fonte não desenha, como emojis: sairiam como quadrados vazios."""
    kept = "".join(char for char in text if _drawable(char))
    return "\n".join(" ".join(line.split()) for line in kept.splitlines()).strip()


def _words(text: str) -> list[str]:
    """Palavras que podem mudar de linha; "R$ 10" fica sempre junto."""
    return re.split(r"(?<!R\$)\s+", text.strip()) if text.strip() else []


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines = []
    for paragraph in text.splitlines():
        line = ""
        for word in _words(paragraph):
            candidate = f"{line} {word}".strip()
            if font.getlength(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            # Palavra maior que a linha, como um código ou endereço.
            while font.getlength(word) > width:
                cut = next(
                    n for n in range(len(word) - 1, 0, -1) if font.getlength(word[:n]) <= width
                )
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
    return lines


def _draw_lines(
    draw: ImageDraw.ImageDraw, lines: list[str], font: ImageFont.FreeTypeFont, box: Box, color: str
) -> None:
    x, y, width, height = box
    step = round(font.size * LINE_HEIGHT)
    top = y + (height - step * len(lines)) // 2
    for index, line in enumerate(lines):
        center = (x + width // 2, top + step * index + step // 2)
        draw.text(center, line, font=font, fill=color, anchor="mm")


def _badges(draw: ImageDraw.ImageDraw, *, disclosure: bool, simulation: bool) -> None:
    labels = [DISCLOSURE] * disclosure + [SIMULATION] * simulation
    font = _font(SEMIBOLD, 32)
    x = 80
    for label in labels:
        width = round(font.getlength(label)) + 44
        draw.rounded_rectangle((x, 160, x + width, 216), 28, fill="#000000A6")
        draw.text((x + width // 2, 188), label, font=font, fill="#FFFFFF", anchor="mm")
        x += width + 16


def _draw_text(canvas: Image.Image, template: Template, text: str, *, has_media: bool) -> None:
    x, _, width, _ = template.text
    # Sem mídia, o texto ganha o centro da tela.
    box = template.text if has_media else (x, 560, width, 640)
    # As etiquetas ocupam espaço dos lados e entre as linhas.
    side = LABEL_PADDING if template.text_fill else 0
    name = _title_font(template, text)
    for size in TEXT_SIZES:
        font = _font(name, size)
        lines = _wrap(text, font, box[2] - 2 * side)
        if len(lines) * size * LINE_HEIGHT <= box[3]:
            break
    draw = ImageDraw.Draw(canvas)
    if template.text_fill:
        step = round(font.size * LINE_HEIGHT)
        top = box[1] + (box[3] - step * len(lines)) // 2
        center = box[0] + box[2] // 2
        for index, line in enumerate(lines):
            half = round(font.getlength(line)) // 2 + side
            y = top + step * index
            draw.rounded_rectangle((center - half, y, center + half, y + step), 14,
                                   fill=template.text_fill)  # fmt: skip
    _draw_lines(draw, lines, font, box, template.text_color)


def badges_layer(*, disclosure: bool, simulation: bool) -> Image.Image:
    """Só os avisos, para ficarem parados durante a passagem de uma cena a outra."""
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _badges(ImageDraw.Draw(canvas), disclosure=disclosure, simulation=simulation)
    return canvas


def text_layer(template: Template, text: str, *, has_media: bool) -> Image.Image:
    """Só o texto da cena, para entrar com movimento."""
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    _draw_text(canvas, template, drawable_text(text), has_media=has_media)
    return canvas


def foreground(
    template: Template,
    text: str,
    *,
    has_media: bool,
    disclosure: bool,
    simulation: bool = False,
    draw_text: bool = True,
) -> Image.Image:
    """Tudo o que fica por cima da mídia: moldura do modelo, texto e avisos."""
    if has_media:
        x, y, width, height = template.frame
        hole = Image.new("L", (WIDTH, HEIGHT), 255)
        ImageDraw.Draw(hole).rounded_rectangle(
            (x, y, x + width - 1, y + height - 1), template.radius, fill=0
        )
        canvas = Image.new("RGBA", (WIDTH, HEIGHT), template.background)
        canvas.putalpha(hole)
        if template.shade and text:
            # Uniforme atrás do texto e depois some aos poucos.
            shade = Image.new("RGBA", (WIDTH, SHADE_HEIGHT), "#000000")
            alpha = Image.linear_gradient("L").rotate(180).resize(shade.size)
            shade.putalpha(alpha.point(lambda value: min(value * 2, 160)))
            canvas.alpha_composite(shade)
    else:
        canvas = Image.new("RGBA", (WIDTH, HEIGHT), template.background)

    text = drawable_text(text)
    if text and draw_text:
        _draw_text(canvas, template, text, has_media=has_media)
    _badges(ImageDraw.Draw(canvas), disclosure=disclosure, simulation=simulation)
    return canvas


@dataclass(frozen=True)
class CaptionPart:
    text: str
    start: float
    end: float
    # Tempo de cada palavra de text.split(), quando a voz o informa.
    words: tuple[tuple[float, float], ...] = ()


def _screens(template: Template, caption: str) -> list[str]:
    """Divide a legenda em telas de até três linhas."""
    font = _font(SEMIBOLD, CAPTION_SIZE)
    width = template.caption[2] - 2 * CAPTION_PADDING
    parts: list[str] = []
    current = ""
    for word in _words(drawable_text(caption)):
        candidate = f"{current} {word}".strip()
        lines = _wrap(candidate, font, width)
        # Frase terminada com duas linhas cheias: a próxima começa em outra tela.
        finished = current.endswith((".", "!", "?")) and len(_wrap(current, font, width)) > 1
        if current and (len(lines) > CAPTION_LINES or finished):
            parts.append(current)
            candidate = word
        current = candidate
    if current:
        parts.append(current)
    return parts


def _short_screens(caption: str) -> list[str]:
    """Divide a legenda em trechos curtos, sem atravessar a pontuação."""
    parts: list[str] = []
    current = ""
    for word in _words(drawable_text(caption)):
        candidate = f"{current} {word}".strip()
        if current and (len(candidate) > WORDS_CHARS or current[-1] in ".!?:;"):
            parts.append(current)
            candidate = word
        current = candidate
    return [*parts, current] if current else parts


def split_caption(
    template: Template, caption: str, seconds: float, *, short: bool = False
) -> list[CaptionPart]:
    """Telas da legenda, com tempo proporcional ao texto."""
    parts = _short_screens(caption) if short else _screens(template, caption)
    total = sum(map(len, parts))
    timed, start, read = [], 0.0, 0
    for part in parts:
        read += len(part)
        end = seconds * read / total
        timed.append(CaptionPart(part, start, end))
        start = end
    return timed


def spoken_caption(
    template: Template, caption: str, words: list[tuple[float, float]], *, short: bool
) -> list[CaptionPart]:
    """Telas da legenda no tempo da voz. words segue as palavras do texto desenhável."""
    timed, position = [], 0
    for part in _short_screens(caption) if short else _screens(template, caption):
        times = tuple(words[position : position + len(part.split())])
        position += len(times)
        timed.append(CaptionPart(part, times[0][0], times[-1][1], times))
    # Cada tela fica até a próxima, sem piscar nas pausas curtas.
    return [
        replace(part, end=following.start if following.start - part.end < 0.6 else part.end + 0.2)
        for part, following in zip(timed, timed[1:], strict=False)
    ] + timed[-1:]


def words_image(template: Template, text: str, current: int | None) -> Image.Image:
    """Legenda grande, sem caixa, com a palavra atual em destaque. Só a faixa da legenda."""
    canvas = Image.new("RGBA", (WIDTH, WORDS_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    x, _, width, _ = template.caption
    name = _title_font(template, text)
    for size in range(WORDS_SIZE, 35, -4):
        font = _font(name, size)
        lines = _wrap(text, font, width - 2 * STROKE)
        if len(lines) <= WORDS_LINES:
            break
    dark_text = ImageColor.getrgb(template.caption_color)[0] < 128
    outline = "#FFFFFF" if dark_text else "#000000"
    step, gap, number = round(size * LINE_HEIGHT), font.getlength(" "), 0
    top = (WORDS_HEIGHT - step * len(lines)) // 2
    for index, line in enumerate(lines):
        left = x + (width - font.getlength(line)) / 2
        for word in line.split():
            color = template.accent if number == current else template.caption_color
            place = (round(left), top + step * index + step // 2)
            draw.text(place, word, font=font, fill=color, anchor="lm",
                      stroke_width=STROKE, stroke_fill=outline)  # fmt: skip
            left += font.getlength(word) + gap
            number += 1
    return canvas


def words_top(template: Template) -> int:
    _, y, _, height = template.caption
    return y + (height - WORDS_HEIGHT) // 2


def caption_image(template: Template, text: str) -> Image.Image:
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    font = _font(SEMIBOLD, CAPTION_SIZE)
    x, y, width, height = template.caption
    lines = _wrap(text, font, width - 2 * CAPTION_PADDING)[: CAPTION_LINES + 1]
    if template.caption_fill:
        half_width = round(max(map(font.getlength, lines))) // 2 + CAPTION_PADDING
        half_height = round(len(lines) * CAPTION_SIZE * LINE_HEIGHT) // 2 + CAPTION_PADDING // 2
        cx, cy = x + width // 2, y + height // 2
        area = (cx - half_width, cy - half_height, cx + half_width, cy + half_height)
        draw.rounded_rectangle(area, 24, fill=template.caption_fill)
    _draw_lines(draw, lines, font, template.caption, template.caption_color)
    return canvas


def still(path: Path, size: tuple[int, int], *, cover: bool) -> Image.Image:
    """Foto no tamanho da moldura: preenchendo (com corte) ou inteira sobre ela mesma desfocada."""
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as source:
        rgba = source.convert("RGBA")
    image = Image.new("RGB", rgba.size, "#FFFFFF")
    image.paste(rgba, mask=rgba.getchannel("A"))
    if cover:
        return ImageOps.fit(image, size, Image.Resampling.LANCZOS)
    small = ImageOps.fit(image, (max(size[0] // 8, 1), max(size[1] // 8, 1)))
    canvas = small.filter(ImageFilter.GaussianBlur(14)).resize(size, Image.Resampling.BICUBIC)
    whole = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    canvas.paste(whole, ((size[0] - whole.width) // 2, (size[1] - whole.height) // 2))
    return canvas
