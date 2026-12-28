"""Execução do FFmpeg. O binário vem do pacote imageio-ffmpeg, com versão fixa no uv.lock."""

import subprocess
import tempfile
import threading
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg

DETAIL_CHARS = 2000
# O formato é imposto pela assinatura do arquivo: um arquivo disfarçado de lista de
# reprodução, por exemplo, não consegue fazer o FFmpeg abrir outros arquivos ou endereços.
DEMUXERS = {
    "video/mp4": "mov",
    "video/quicktime": "mov",
    "image/heic": "mov",
    "video/webm": "matroska",
    "audio/mp4": "mov",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
}


class FfmpegError(Exception):
    def __init__(self, detail: str, *, timed_out: bool = False) -> None:
        super().__init__(detail)
        self.detail = detail
        self.timed_out = timed_out


@lru_cache
def executable() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


# Mesmo teto de files.py, aplicado antes de o decodificador reservar memória.
MAX_PIXELS = 25_000_000


def source_args(path: Path, content_type: str) -> list[str]:
    limits = ["-max_pixels", str(MAX_PIXELS)]
    return ["-protocol_whitelist", "file", *limits, "-f", DEMUXERS[content_type], "-i", str(path)]


def run(
    args: list[str], *, timeout: float, on_progress: Callable[[dict[str, str]], None] | None = None
) -> dict[str, str]:
    """Roda até o fim e devolve o último bloco de progresso (frame, out_time_us...).

    Se on_progress lançar uma exceção, o processo é encerrado e ela segue adiante.
    """
    command = [executable(), "-hide_banner", "-nostdin", "-v", "error", "-nostats", "-y"]
    command += ["-progress", "pipe:1", *args]
    progress: dict[str, str] = {}
    expired = threading.Event()
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(  # noqa: S603  (lista de argumentos, sem shell)
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, text=True
        )

        def expire() -> None:
            expired.set()
            process.kill()

        timer = threading.Timer(timeout, expire)
        timer.start()
        try:
            for line in process.stdout:
                key, _, value = line.strip().partition("=")
                progress[key] = value.strip()
                if key == "progress" and on_progress:
                    on_progress(progress)
            process.wait()
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdout.close()
        errors.seek(0)
        detail = errors.read().decode(errors="replace").strip()[-DETAIL_CHARS:]
    if expired.is_set():
        raise FfmpegError(detail, timed_out=True)
    if process.returncode != 0:
        raise FfmpegError(detail or f"código de saída {process.returncode}")
    return progress


def describe(path: Path, content_type: str) -> str:
    """O que o FFmpeg diz sobre o arquivo. Sem saída pedida, ele descreve e termina com erro."""
    command = [executable(), "-hide_banner", "-nostdin", *source_args(path, content_type)]
    try:
        done = subprocess.run(command, capture_output=True, timeout=60, check=False)  # noqa: S603
    except subprocess.TimeoutExpired as exc:
        raise FfmpegError("tempo esgotado na leitura", timed_out=True) from exc
    return done.stderr.decode(errors="replace")


def _microseconds(progress: dict[str, str]) -> int:
    value = progress.get("out_time_us", "")
    return int(value) if value.isdigit() else 0


def stream_duration_ms(path: Path, content_type: str, stream: str) -> int:
    """Lê todos os pacotes da faixa ("v" ou "a"), sem decodificar. Falha se ela não existir."""
    args = [*source_args(path, content_type), "-map", f"0:{stream}:0", "-c", "copy"]
    return _microseconds(run([*args, "-f", "null", "-"], timeout=30)) // 1000


def has_audio(path: Path, content_type: str) -> bool:
    try:
        return stream_duration_ms(path, content_type, "a") > 0
    except FfmpegError:
        return False


def photo_ppm(path: Path, *, limit_bytes: int) -> Path:
    """Decodifica uma foto HEIC, formato padrão do iPhone, já na posição certa.

    limit_bytes para a gravação: uma imagem enorme não ocupa o disco inteiro.
    """
    target = path.with_suffix(".ppm")
    args = [*source_args(path, "image/heic"), "-frames:v", "1", "-fs", str(limit_bytes)]
    run([*args, str(target)], timeout=60)
    return target


def first_frame_png(path: Path, content_type: str) -> bytes:
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "frame.png"
        run(
            [*source_args(path, content_type), "-map", "0:v:0", "-frames:v", "1", str(target)],
            timeout=30,
        )
        return target.read_bytes()
