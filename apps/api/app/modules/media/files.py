"""Validação dos arquivos enviados pelo usuário. O sistema nunca baixa mídia de sites."""

import re
import tempfile
import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from app.core import ffmpeg
from app.core.errors import FieldError

MAX_AV_BYTES = 50 * 1024 * 1024
MAX_IMAGE_BYTES = MAX_AV_BYTES
MAX_PROOF_BYTES = 5 * 1024 * 1024
MAX_PIXELS = ffmpeg.MAX_PIXELS
# Fotos de celular são reduzidas a este lado: sobra para o vídeo, mesmo com aproximação.
MAX_IMAGE_PIXELS = 50_000_000
STORED_SIDE = 4096
# Acima disso, um PNG sem perdas vira JPEG ou WebP para não encher o banco.
MAX_LOSSLESS_BYTES = 5 * 1024 * 1024
THUMBNAIL_SIZE = (320, 320)
FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
HEIC_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"mif1", b"msf1"}


@dataclass(frozen=True)
class ProcessedFile:
    kind: str
    content: bytes
    content_type: str
    thumbnail: bytes | None = None
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None


def _detect_audio_video(raw: bytes) -> tuple[str, str] | None:
    """Reconhece o formato pela assinatura do arquivo, não pelo nome."""
    head = raw[:4096]
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in {b"M4A ", b"M4B "}:
            return "audio", "audio/mp4"
        if brand == b"qt  ":
            return "video", "video/quicktime"
        if re.match(rb"iso|mp4|avc1|MSNV|M4V|dash|hvc1", brand):
            return "video", "video/mp4"
        return None
    if head.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in head:
        return "video", "video/webm"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "audio", "audio/wav"
    if head.startswith(b"ID3") or re.match(rb"\xff[\xfa\xfb\xf2\xf3]", head):
        return "audio", "audio/mpeg"
    return None


def process_file(raw: bytes) -> ProcessedFile:
    if not raw:
        raise FieldError("file", "O arquivo está vazio.")
    if raw[4:8] == b"ftyp" and raw[8:12] in HEIC_BRANDS:
        return _process_heic(raw)
    detected = _detect_audio_video(raw)
    if detected is None:
        return _process_image(raw)
    if len(raw) > MAX_AV_BYTES:
        raise FieldError("file", "O arquivo passa de 50 MB.")
    kind, content_type = detected
    try:
        return inspect_audio_video(raw, kind, content_type)
    except ffmpeg.FfmpegError as exc:
        what = "de vídeo" if kind == "video" else "de áudio"
        raise FieldError("file", f"Arquivo danificado ou sem faixa {what}.") from exc


def inspect_audio_video(raw: bytes, kind: str, content_type: str) -> ProcessedFile:
    """Mede a duração e, em vídeos, decodifica o primeiro quadro para a miniatura."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "media"
        path.write_bytes(raw)
        duration = ffmpeg.stream_duration_ms(path, content_type, kind[0])
        if duration <= 0:
            raise ffmpeg.FfmpegError("duração zero")
        if kind == "audio":
            return ProcessedFile(kind, raw, content_type, duration_ms=duration)
        with Image.open(BytesIO(ffmpeg.first_frame_png(path, content_type))) as frame:
            image = frame.convert("RGB")
    if image.width * image.height > MAX_PIXELS:
        raise ffmpeg.FfmpegError("resolução grande demais")
    return ProcessedFile(
        kind, raw, content_type, _thumbnail(image), image.width, image.height, duration
    )


def process_proof(raw: bytes) -> tuple[bytes, str]:
    if len(raw) > MAX_PROOF_BYTES:
        raise FieldError("file", "O arquivo passa de 5 MB.")
    if raw.startswith(b"%PDF-"):
        return raw, "application/pdf"
    if not raw:
        raise FieldError("file", "O arquivo está vazio.")
    processed = _process_image(raw)
    return processed.content, processed.content_type


def _thumbnail(image: Image.Image) -> bytes:
    buffer = BytesIO()
    reduced = image.copy()
    reduced.thumbnail(THUMBNAIL_SIZE)
    reduced.save(buffer, "WEBP", quality=80)
    return buffer.getvalue()


def _process_heic(raw: bytes) -> ProcessedFile:
    if len(raw) > MAX_IMAGE_BYTES:
        raise FieldError("file", "A imagem passa de 50 MB.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "foto.heic"
        path.write_bytes(raw)
        try:
            target = ffmpeg.photo_ppm(path, limit_bytes=3 * MAX_IMAGE_PIXELS + 1024)
            raw = target.read_bytes()
        except (ffmpeg.FfmpegError, OSError) as exc:
            raise FieldError("file", "Formato não aceito ou arquivo danificado.") from exc
    return _decode_image(raw, ["PPM"])


def _process_image(raw: bytes) -> ProcessedFile:
    if len(raw) > MAX_IMAGE_BYTES:
        raise FieldError("file", "A imagem passa de 50 MB.")
    return _decode_image(raw, list(FORMATS))


def _decode_image(raw: bytes, formats: list[str]) -> ProcessedFile:
    """Decodifica e regrava a imagem: descarta metadados (como GPS) e conteúdo escondido."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            source = Image.open(BytesIO(raw), formats=formats)
        image_format = "JPEG" if source.format == "PPM" else source.format
        # Em JPEG, reduz já na leitura: fotos de 200 megapixels não ocupam a memória inteira.
        source.draft("RGB", (STORED_SIDE, STORED_SIDE))
        too_large = source.width * source.height > MAX_IMAGE_PIXELS
        if not too_large:
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGBA" if image.has_transparency_data else "RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise FieldError("file", "Formato não aceito ou arquivo danificado.") from exc
    if too_large:
        raise FieldError("file", "A imagem passa de 50 megapixels.")

    image.info.clear()
    image.thumbnail((STORED_SIDE, STORED_SIDE), Image.Resampling.LANCZOS)
    content = _encoded(image, image_format)
    if image_format == "PNG" and len(content) > MAX_LOSSLESS_BYTES:
        image_format = "WEBP" if image.mode == "RGBA" else "JPEG"
        content = _encoded(image, image_format)
    return ProcessedFile(
        "image", content, FORMATS[image_format], _thumbnail(image), image.width, image.height
    )


def _encoded(image: Image.Image, image_format: str) -> bytes:
    buffer = BytesIO()
    options = {} if image_format == "PNG" else {"quality": 90}
    image.save(buffer, image_format, **options)
    return buffer.getvalue()
