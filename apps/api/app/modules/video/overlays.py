"""Textos, legendas e imagens preparados com Pillow, para o FFmpeg só sobrepor."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.modules.video.templates import HEIGHT, WIDTH, Box, Template

FONTS = Path(__file__).parent / "fonts"
BOLD, SEMIBOLD = "Inter-Bold.ttf", "Inter-SemiBold.ttf"
TEXT_SIZES = range(92, 35, -4)
CAPTION_SIZE = 52
CAPTION_LINES = 3
LINE_HEIGHT = 1.22
CAPTION_PADDING = 28
SHADE_HEIGHT = 960
DISCLOSURE = "Publicidade"


@lru_cache
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    # Basic: o mesmo desenho em qualquer computador, sem depender de biblioteca do sistema.
    return ImageFont.truetype(FONTS / name, size, layout_engine=ImageFont.Layout.BASIC)


@lru_cache(maxsize=2048)
def _drawable(char: str) -> bool:
    if char.isspace():
        return True
    font = _font(BOLD, 40)
    missing = font.getmask("\U0010ffff")
    glyph = font.getmask(char)
    return (glyph.size, bytes(glyph)) != (missing.size, bytes(missing))


def drawable_text(text: str) -> str:
    """Tira o que a fonte não desenha, como emojis: sairiam como quadrados vazios."""
    kept = "".join(char for char in text if _drawable(char))
    return "\n".join(" ".join(line.split()) for line in kept.splitlines()).strip()


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines = []
    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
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


def foreground(template: Template, text: str, *, has_media: bool, disclosure: bool) -> Image.Image:
    """Tudo o que fica por cima da mídia: moldura do modelo, texto e aviso de publicidade."""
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

    draw = ImageDraw.Draw(canvas)
    text = drawable_text(text)
    if text:
        x, _, width, _ = template.text
        # Sem mídia, o texto ganha o centro da tela.
        box = template.text if has_media else (x, 560, width, 640)
        for size in TEXT_SIZES:
            font = _font(BOLD, size)
            lines = _wrap(text, font, box[2])
            if len(lines) * size * LINE_HEIGHT <= box[3]:
                break
        _draw_lines(draw, lines, font, box, template.text_color)
    if disclosure:
        font = _font(SEMIBOLD, 32)
        width = round(font.getlength(DISCLOSURE)) + 44
        area = (80, 160, 80 + width, 216)
        draw.rounded_rectangle(area, 28, fill="#000000A6")
        draw.text((80 + width // 2, 188), DISCLOSURE, font=font, fill="#FFFFFF", anchor="mm")
    return canvas


@dataclass(frozen=True)
class CaptionPart:
    text: str
    start: float
    end: float


def split_caption(template: Template, caption: str, seconds: float) -> list[CaptionPart]:
    """Divide a legenda em telas de até três linhas, com tempo proporcional ao texto."""
    font = _font(SEMIBOLD, CAPTION_SIZE)
    width = template.caption[2] - 2 * CAPTION_PADDING
    parts: list[str] = []
    current = ""
    for word in drawable_text(caption).split():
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

    total = sum(map(len, parts))
    timed, start, read = [], 0.0, 0
    for part in parts:
        read += len(part)
        end = seconds * read / total
        timed.append(CaptionPart(part, start, end))
        start = end
    return timed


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
