# SPDX-License-Identifier: GPL-3.0-or-later
"""Serviço HTTP de narração. Só fala com a API e o worker, por uma rede sem internet."""

import base64
import hashlib
import io
import json
import logging
import os
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from piper_tts import PiperVoice
from piper_tts.config import SynthesisConfig

from leitura import read

VOICES = ("cadu", "jeff")
FOLDER = Path(os.environ.get("VOZES_DIR", "/srv/vozes"))
CACHE = Path(os.environ.get("CACHE_DIR", "/srv/cache"))
MAX_CHARS = 1000
MAX_BODY = 16_000
CACHE_BYTES = 200 * 1024 * 1024
# Mudar a leitura ou a voz muda este número, e as falas guardadas deixam de valer.
RECIPE = "2"

logger = logging.getLogger("voz")


class Speaker:
    def __init__(self) -> None:
        self._voices: dict[str, PiperVoice] = {}
        # Uma fala por vez: o modelo já usa todos os núcleos.
        self._lock = threading.Lock()

    def speak(self, text: str, voice: str, speed: int) -> bytes:
        key = hashlib.sha256(json.dumps([RECIPE, text, voice, speed]).encode()).hexdigest()
        path = CACHE / f"{key}.json"
        with self._lock:
            # A mesma frase devolve sempre o mesmo áudio: cada síntese varia um pouco,
            # e as cenas já foram medidas com a primeira.
            if path.is_file():
                path.touch()
                return path.read_bytes()
            result = json.dumps(self._synthesize(text, voice, speed)).encode()
            partial = path.with_suffix(".part")
            partial.write_bytes(result)
            partial.replace(path)
            self._trim()
        return result

    def _synthesize(self, text: str, voice: str, speed: int) -> dict:
        if voice not in self._voices:
            self._voices[voice] = PiperVoice.load(FOLDER / f"{voice}.onnx")
        model = self._voices[voice]
        # O modelo tem um ritmo próprio; 100 é o dele.
        config = SynthesisConfig(length_scale=model.config.length_scale * 100 / speed)
        words = text.split()
        spoken = read(words)
        audio, groups, elapsed, rate = [], [], 0, model.config.sample_rate
        for chunk in model.synthesize(" ".join(filter(None, spoken)), config, True):
            audio.append(chunk.audio_int16_bytes)
            samples = len(chunk.audio_int16_bytes) // 2
            groups += sound_groups(chunk.phoneme_alignments, elapsed)
            elapsed += samples
        if not elapsed:
            raise ValueError("Nada para falar.")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(rate)
            file.writeframes(b"".join(audio))
        times, exact = word_times(words, spoken, groups, elapsed)
        return {
            "audio": base64.b64encode(buffer.getvalue()).decode(),
            "seconds": elapsed / rate,
            "exact": exact,
            "words": [
                {"text": word, "start": start / rate, "end": end / rate}
                for word, (start, end) in zip(words, times, strict=True)
            ],
        }

    def _trim(self) -> None:
        files = sorted(CACHE.glob("*.json"), key=lambda file: file.stat().st_mtime)
        total = sum(file.stat().st_size for file in files)
        for file in files[:-1]:
            if total <= CACHE_BYTES:
                break
            total -= file.stat().st_size
            file.unlink()


def sound_groups(alignments, start: int) -> list[tuple[int, int]]:
    """Início e fim, em amostras, de cada palavra falada; o espaço separa as palavras."""
    groups: list[tuple[int, int]] = []
    position, first = start, None
    for item in alignments or ():
        end = position + item.num_samples
        if item.phoneme.isspace():
            if first is not None:
                groups.append((first, position))
            first = None
        elif first is None and item.phoneme not in "^$_":
            first = position
        position = end
    if first is not None:
        groups.append((first, position))
    return groups


def word_times(
    words: list[str], spoken: list[str], groups: list[tuple[int, int]], total: int
) -> tuple[list[tuple[int, int]], bool]:
    """Tempo de cada palavra escrita. Sem contagem igual, reparte pelo tamanho."""
    counts = [len(text.split()) for text in spoken]
    times, position = [], 0
    if sum(counts) == len(groups):
        for count in counts:
            if count:
                start, end = groups[position][0], groups[position + count - 1][1]
            else:
                start = end = times[-1][1] if times else 0
            times.append((start, end))
            position += count
        return times, True
    sizes = [len(text) + 1 if text else 0 for text in spoken]
    read_so_far = 0
    for size in sizes:
        start = total * read_so_far // sum(sizes)
        read_so_far += size
        times.append((start, total * read_so_far // sum(sizes)))
    return times, False


def validate(data) -> tuple[str, str, int]:
    text, voice, speed = data["text"], data["voice"], data["speed"]
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
        raise ValueError("Texto vazio ou longo demais.")
    if voice not in VOICES:
        raise ValueError("Voz desconhecida.")
    if type(speed) is not int or not 70 <= speed <= 140:
        raise ValueError("Velocidade fora do limite.")
    return text, voice, speed


class Handler(BaseHTTPRequestHandler):
    speaker = Speaker()
    timeout = 60

    def _reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path != "/saude":
            return self._reply(404, b"{}")
        ready = [voice for voice in VOICES if (FOLDER / f"{voice}.onnx").is_file()]
        self._reply(200, json.dumps({"voices": ready}).encode())

    def do_POST(self) -> None:
        if self.path != "/falar":
            return self._reply(404, b"{}")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_BODY:
                raise ValueError("Pedido vazio ou grande demais.")
            request = validate(json.loads(self.rfile.read(size)))
            body = self.speaker.speak(*request)
        except (ValueError, KeyError, TypeError) as exc:
            return self._reply(422, json.dumps({"error": str(exc)}).encode())
        except Exception:
            logger.exception("falha_na_sintese")
            return self._reply(500, b"{}")
        self._reply(200, body)

    def log_message(self, *args) -> None:
        """Sem registro por pedido: o texto do vídeo não vai para os logs."""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    CACHE.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(("0.0.0.0", 8001), Handler).serve_forever()  # noqa: S104
