"""Desenho dos modelos verticais, em uma tela de 1080 × 1920.

As áreas de texto ficam longe do topo, da base e da lateral direita, onde os aplicativos
costumam pôr botões e a descrição do vídeo.
"""

from dataclasses import dataclass

WIDTH, HEIGHT = 1080, 1920
Box = tuple[int, int, int, int]  # x, y, largura, altura


@dataclass(frozen=True)
class Template:
    key: str
    label: str
    description: str
    background: str
    text_color: str
    caption_color: str
    frame: Box
    text: Box
    caption: Box
    radius: int = 0
    # Fundo atrás de cada legenda; sem ele, o texto fica direto sobre a cor do modelo.
    caption_fill: str | None = None
    # Escurece o topo da imagem para o texto continuar legível.
    shade: bool = False
    fade_seconds: float = 0


TEMPLATES = {
    template.key: template
    for template in (
        Template(
            key="fullscreen",
            label="Tela cheia",
            description="A mídia ocupa a tela, com texto no alto e legenda embaixo.",
            background="#14191C",
            text_color="#FFFFFF",
            caption_color="#FFFFFF",
            frame=(0, 0, WIDTH, HEIGHT),
            text=(80, 250, 920, 330),
            caption=(80, 1270, 860, 250),
            caption_fill="#000000B8",
            shade=True,
        ),
        Template(
            key="card",
            label="Vitrine",
            description="A mídia aparece em cartão sobre fundo claro, bom para fotos de produto.",
            background="#F3EDE2",
            text_color="#1D2A26",
            caption_color="#1D2A26",
            frame=(70, 560, 940, 760),
            text=(80, 250, 920, 270),
            caption=(80, 1355, 860, 250),
            radius=44,
            fade_seconds=0.25,
        ),
        Template(
            key="panel",
            label="Painel",
            description="A mídia fica em cima e os textos em um painel colorido.",
            background="#0B4F43",
            text_color="#FFFFFF",
            caption_color="#E4F3EE",
            frame=(0, 0, WIDTH, 1040),
            text=(80, 1085, 860, 250),
            caption=(80, 1350, 860, 230),
        ),
    )
}
