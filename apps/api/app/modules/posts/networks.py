"""O que muda entre as redes. Nada aqui se conecta a elas: isso fica em app/modules/publishing.

Os limites não vêm de uma API e as redes os alteram sem aviso. O de texto é o menor valor
aceito pelas duas; o de hashtags é só uma recomendação.
"""

from dataclasses import dataclass
from enum import StrEnum


class Network(StrEnum):
    TIKTOK = "tiktok"
    INSTAGRAM = "instagram"


@dataclass(frozen=True)
class NetworkRules:
    label: str
    steps: tuple[str, ...]
    max_text: int = 2200
    advised_hashtags: int = 5


NETWORKS = {
    Network.TIKTOK: NetworkRules(
        label="TikTok",
        steps=(
            "No aplicativo ou no site do TikTok, crie uma publicação e envie video.mp4.",
            "Copie o texto de legenda.txt e cole na descrição.",
            "Ligue a opção que identifica conteúdo comercial ou publicidade.",
        ),
    ),
    Network.INSTAGRAM: NetworkRules(
        label="Instagram",
        steps=(
            "No aplicativo do Instagram, crie um reel e escolha video.mp4.",
            "Copie o texto de legenda.txt e cole na legenda.",
            "Se a sua conta tiver a opção de identificar publicidade ou parceria, ligue-a.",
        ),
    ),
}


def published_text(caption: str, hashtags: list[str]) -> str:
    """O texto exatamente como será colado na rede."""
    return "\n\n".join(filter(None, (caption, " ".join(hashtags))))


def text_length(text: str) -> int:
    """Conta como as redes contam: um emoji pode valer dois caracteres ou mais."""
    return len(text.encode("utf-16-le")) // 2
