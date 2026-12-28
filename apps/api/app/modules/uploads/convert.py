"""Confere o vídeo enviado e deixa um MP4 que as duas redes e o navegador aceitam.

O que já serve só troca de embalagem, sem perder qualidade. O resto é convertido com o FFmpeg
que o sistema já usa. O arquivo enviado não é alterado.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core import ffmpeg

MIN_SECONDS, MAX_SECONDS = 3, 15 * 60
SHORT_SIDE, LONG_SIDE = 1080, 1920
MIN_FPS, MAX_FPS = 23, 60
MAX_OUTPUT_BYTES = 280 * 1024 * 1024
MAX_VIDEO_KBPS, AUDIO_KBPS = 8000, 160
CONVERT_TIMEOUT = 24 * 60
CHECK_TIMEOUT = 5 * 60
TO_SDR = (
    "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
    "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,"
)
Progress = Callable[[int], None]
DAMAGED = "O arquivo está danificado e não pôde ser lido. Confira se ele abre no seu aparelho."


class VideoProblem(Exception):
    """Motivo claro para a pessoa, com o detalhe técnico à parte."""

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


@dataclass(frozen=True)
class Source:
    codec: str
    pixels: str
    width: int
    height: int
    rotation: int
    square: bool
    fps: float | None
    hdr: bool
    audio: str | None
    audio_hz: int
    seconds: float | None

    @property
    def shown(self) -> tuple[int, int]:
        """Largura e altura como a pessoa vê, já girado."""
        turned = self.rotation % 180 == 90
        return (self.height, self.width) if turned else (self.width, self.height)


@dataclass(frozen=True)
class Prepared:
    converted: bool
    width: int
    height: int
    duration_ms: int
    has_sound: bool


def read(text: str) -> Source:
    """Interpreta a descrição do FFmpeg. Capas embutidas não contam como vídeo."""
    if "Stream #" not in text:
        raise VideoProblem(DAMAGED, text[-1000:])
    video = next(
        (
            line
            for line in re.findall(r"^\s*Stream #\S+.*?: Video: (.*)$", text, re.MULTILINE)
            if "(attached pic)" not in line
        ),
        None,
    )
    size = video and re.search(r"[ ,](\d{2,5})x(\d{2,5})\b", video)
    if not size:
        raise VideoProblem("Não encontrei imagem de vídeo neste arquivo.", text[-1000:])
    audio = re.search(r"^\s*Stream #\S+.*?: Audio: (\w+)(.*)$", text, re.MULTILINE)
    rotation = re.search(r"rotation of (-?[\d.]+) degrees", text)
    duration = re.search(r"^\s*Duration: (\d+):(\d+):([\d.]+)", text, re.MULTILINE)
    fps = re.search(r"([\d.]+) fps\b", video)
    ratio = re.search(r"SAR (\d+):(\d+)", video)
    pixels = re.search(r"\b(yuvj?\d+\w*|gbr\w*|rgb\w*|nv\d+\w*|p010\w*)", video)
    hertz = audio and re.search(r"(\d+) Hz", audio[2])
    hours, minutes, seconds = map(float, duration.groups()) if duration else (0, 0, 0)
    return Source(
        codec=re.match(r"\w+", video)[0],
        pixels=pixels[1] if pixels else "",
        width=int(size[1]),
        height=int(size[2]),
        rotation=round(float(rotation[1])) if rotation else 0,
        square=ratio is None or ratio[1] == ratio[2],
        fps=float(fps[1]) if fps else None,
        hdr=bool(re.search(r"smpte2084|arib-std-b67", video)),
        audio=audio[1] if audio else None,
        audio_hz=int(hertz[1]) if hertz else 0,
        seconds=hours * 3600 + minutes * 60 + seconds if duration else None,
    )


def is_ready(source: Source, content_type: str) -> bool:
    return (
        content_type in ("video/mp4", "video/quicktime")
        and source.codec == "h264"
        and source.pixels == "yuv420p"
        and source.rotation == 0
        and source.square
        and source.width % 2 == 0
        and source.height % 2 == 0
        and min(source.width, source.height) <= SHORT_SIDE
        and max(source.width, source.height) <= LONG_SIDE
        and source.fps is not None
        and MIN_FPS <= source.fps <= MAX_FPS
        and source.audio in (None, "aac")
        and source.audio_hz <= 48000
    )


def _even(value: float) -> int:
    return max(round(value / 2) * 2, 2)


def _convert_args(source: Source, seconds: float) -> list[str]:
    width, height = source.shown
    factor = min(1, SHORT_SIDE / min(width, height), LONG_SIDE / max(width, height))
    fps = source.fps or 30
    fps = 30 if fps < MIN_FPS else min(fps, MAX_FPS)
    # Cabe no limite das redes mesmo no vídeo mais longo.
    room = int(MAX_OUTPUT_BYTES * 8 / 1000 / seconds) - AUDIO_KBPS
    rate = min(MAX_VIDEO_KBPS, room)
    # O FFmpeg gira a imagem antes dos filtros.
    scale = f"scale={_even(width * factor)}:{_even(height * factor)},setsar=1,"
    return [
        *("-vf", f"fps={fps},{scale}{TO_SDR if source.hdr else ''}format=yuv420p"),
        *("-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high"),
        *("-maxrate", f"{rate}k", "-bufsize", f"{2 * rate}k", "-g", str(round(fps * 2))),
        *("-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"),
        *("-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ar", "48000", "-ac", "2"),
    ]


def _write(
    path: Path,
    content_type: str,
    target: Path,
    args: list[str],
    seconds: float,
    on_progress: Progress,
) -> None:
    def report(progress: dict[str, str]) -> None:
        done = progress.get("out_time_us", "")
        on_progress(min(int(int(done) / 10_000 / seconds), 99) if done.isdigit() else 0)

    ffmpeg.run(
        [
            *ffmpeg.source_args(path, content_type),
            *("-map", "0:V:0", "-map", "0:a:0?", "-dn", "-sn"),
            # Não leva adiante a localização e o modelo do aparelho.
            *("-map_metadata", "-1", "-map_chapters", "-1"),
            *args,
            *("-movflags", "+faststart", "-f", "mp4", str(target)),
        ],
        timeout=CONVERT_TIMEOUT,
        on_progress=report,
    )


def _complete(target: Path, seconds: float) -> int:
    """Mede o que saiu. Muito menos que o declarado é um arquivo cortado no meio."""
    duration = ffmpeg.stream_duration_ms(target, "video/mp4", "v")
    missing = seconds - duration / 1000
    if missing > 1 and missing > seconds * 0.05:
        raise VideoProblem(
            "O arquivo está incompleto ou danificado: o vídeo para antes do fim."
            " Abra-o no seu aparelho, exporte de novo e envie outra vez.",
            f"declarado {seconds:.1f} s, legível {duration / 1000:.1f} s",
        )
    return duration


def _copy(
    path: Path, content_type: str, target: Path, seconds: float, on_progress: Progress
) -> int | None:
    """Troca só a embalagem. None: há defeitos na imagem ou no som, tente converter."""
    _write(path, content_type, target, ["-c", "copy"], seconds, on_progress)
    duration = _complete(target, seconds)
    check = ["-xerror", *ffmpeg.source_args(target, "video/mp4"), "-map", "0", "-f", "null", "-"]
    try:
        ffmpeg.run(check, timeout=CHECK_TIMEOUT, on_progress=lambda _: on_progress(99))
    except ffmpeg.FfmpegError:
        return None
    return duration


def prepare(path: Path, content_type: str, target: Path, on_progress: Progress) -> Prepared:
    try:
        source = read(ffmpeg.describe(path, content_type))
        width, height = source.shown
        if width * height > ffmpeg.MAX_PIXELS:
            raise VideoProblem("A imagem do vídeo é grande demais. O máximo aceito é 4K.")
        # Gravações do navegador em WebM não dizem a duração: mede lendo o arquivo.
        seconds = source.seconds or ffmpeg.stream_duration_ms(path, content_type, "v") / 1000
        if seconds < MIN_SECONDS:
            raise VideoProblem(f"O vídeo precisa ter ao menos {MIN_SECONDS} segundos.")
        if seconds > MAX_SECONDS:
            raise VideoProblem(f"O vídeo passa de {MAX_SECONDS // 60} minutos.")
        duration = None
        if is_ready(source, content_type):
            duration = _copy(path, content_type, target, seconds, on_progress)
        if converted := duration is None:
            args = _convert_args(source, seconds)
            _write(path, content_type, target, args, seconds, on_progress)
            duration = _complete(target, seconds)
        final = read(ffmpeg.describe(target, "video/mp4"))
    except ffmpeg.FfmpegError as exc:
        if "No space left" in exc.detail:
            raise VideoProblem("Falta espaço em disco para preparar o vídeo.", exc.detail) from exc
        if exc.timed_out:
            raise VideoProblem(
                "O preparo demorou demais. Envie uma versão menor ou mais curta.", exc.detail
            ) from exc
        raise VideoProblem(DAMAGED, exc.detail) from exc
    return Prepared(converted, final.width, final.height, duration, final.audio is not None)
