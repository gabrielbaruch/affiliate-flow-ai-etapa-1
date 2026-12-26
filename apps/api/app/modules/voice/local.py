"""Voz local: o serviço "voz" da pilha, sem internet e sem custo. Veja apps/voz."""

import base64
import json
import logging
import urllib.error
import urllib.request

from app.core.config import get_settings
from app.modules.voice.base import Speech, Voice, VoiceError, Word

logger = logging.getLogger(__name__)
OFFLINE = "O serviço de voz está fora do ar."


class LocalVoice:
    key = "local"
    label = "Voz local (Piper)"
    voices = (
        Voice("cadu", "Cadu", "Voz masculina brasileira."),
        Voice("jeff", "Jeff", "Voz masculina brasileira, um pouco mais rápida."),
    )

    def _call(self, path: str, data: dict | None, timeout: float) -> dict:
        # O endereço vem da configuração, nunca do usuário.
        request = urllib.request.Request(  # noqa: S310
            f"{get_settings().voice_url}{path}", json.dumps(data).encode() if data else None
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.load(response)

    def unavailable_reason(self) -> str | None:
        if not get_settings().voice_url:
            return "O serviço de voz não está instalado."
        try:
            ready = self._call("/saude", None, 2)["voices"]
        except (OSError, ValueError, KeyError):
            return OFFLINE
        return None if ready else OFFLINE

    def speak(self, text: str, voice: str, speed: int) -> Speech:
        if not get_settings().voice_url:
            raise VoiceError("O serviço de voz não está instalado.")
        try:
            data = self._call("/falar", {"text": text, "voice": voice, "speed": speed}, 90)
            return Speech(
                base64.b64decode(data["audio"]),
                data["seconds"],
                tuple(Word(w["text"], w["start"], w["end"]) for w in data["words"]),
            )
        except urllib.error.HTTPError as exc:
            logger.warning("voz_recusou status=%d", exc.code)
            raise VoiceError("A voz não conseguiu ler um dos textos.") from exc
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("voz_fora_do_ar tipo=%s", type(exc).__name__)
            raise VoiceError(f"{OFFLINE} Tente de novo em instantes.") from exc
