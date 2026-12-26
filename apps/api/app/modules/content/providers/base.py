"""Contrato que todo gerador de texto cumpre, local ou de IA.

Para trocar ou acrescentar um provedor: implemente ContentProvider e registre em registry.py.
Nada mais no sistema precisa mudar. A saída passa sempre por content/service.py, que valida
os campos e descarta textos com alegações sem apoio nos fatos.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.modules.content.brief import Brief
from app.modules.content.schemas import ContentFields


class Tone(StrEnum):
    DIRECT = "direct"
    RELAXED = "relaxed"


@dataclass(frozen=True)
class ModelInfo:
    key: str
    label: str
    description: str
    # Preenchido quando o modelo não serve para este produto ou o provedor não está pronto.
    unavailable_reason: str | None = None


@dataclass(frozen=True)
class GenerationRequest:
    model: str
    tone: Tone
    include_price: bool
    count: int
    # Posição da primeira variação: aumentar traz textos diferentes.
    offset: int


class ContentProvider(Protocol):
    key: str
    label: str

    def models(self, brief: Brief) -> list[ModelInfo]:
        """Modelos oferecidos para este produto."""
        ...

    def generate(self, brief: Brief, request: GenerationRequest) -> list[ContentFields]:
        """Gera até request.count textos. Em caso de falha, lança ProviderError."""
        ...
