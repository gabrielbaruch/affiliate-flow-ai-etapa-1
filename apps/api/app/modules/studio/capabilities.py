"""O que o estúdio usa e o que está desligado, com o motivo.

Imagem e vídeo por IA não têm código: são um lugar reservado. Só entram com autorização, por um
adaptador próprio, como os de texto (content/providers) e de voz (voice).
"""

from dataclasses import dataclass

from app.modules.content.providers.registry import all_providers as text_providers
from app.modules.voice.registry import all_providers as voice_providers


@dataclass(frozen=True)
class Capability:
    kind: str
    label: str
    # Vazio quando está em uso.
    unavailable_reason: str | None = None


def capabilities(voice_problem: str | None) -> list[Capability]:
    return [
        *(Capability("Texto", provider.label) for provider in text_providers()),
        *(Capability("Narração", provider.label, voice_problem) for provider in voice_providers()),
        Capability("Legendas", "Tempo de cada palavra, medido na voz", voice_problem),
        Capability("Edição", "FFmpeg, neste computador"),
        Capability(
            "Imagem por IA",
            "Desligado",
            "Precisa de placa de vídeo ou de serviço pago. O estúdio usa as suas mídias.",
        ),
        Capability(
            "Vídeo por IA",
            "Desligado",
            "Precisa de placa de vídeo potente ou de serviço pago.",
        ),
        Capability(
            "Apresentador virtual",
            "Desligado",
            "Precisa de placa de vídeo e de licença de uso comercial.",
        ),
    ]
