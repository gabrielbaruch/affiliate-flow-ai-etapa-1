"""Contrato de quem transforma texto em fala.

Para acrescentar um provedor: implemente VoiceProvider e registre em registry.py. Um provedor
pago só pode entrar com credencial, chave de ativação no .env e confirmação no painel.
"""

from dataclasses import dataclass
from typing import Protocol


class VoiceError(Exception):
    """A fala não pôde ser gerada; a mensagem é para o usuário."""


@dataclass(frozen=True)
class Voice:
    key: str
    label: str
    description: str


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Speech:
    # WAV mono de 16 bits.
    audio: bytes
    seconds: float
    # Uma entrada por palavra de text.split(), na mesma ordem.
    words: tuple[Word, ...]


class VoiceProvider(Protocol):
    key: str
    label: str
    voices: tuple[Voice, ...]

    def unavailable_reason(self) -> str | None:
        """None quando está pronto para falar."""
        ...

    def speak(self, text: str, voice: str, speed: int) -> Speech:
        """O mesmo pedido devolve sempre a mesma fala. Em caso de falha, lança VoiceError."""
        ...
