"""Escreve o comercial e a descrição a partir da análise.

Os textos usam os fatos do cadastro e, no mais, perguntas e convites. O roteiro traz a direção
de cada cena para um gerador de vídeo; escrever o roteiro não gera vídeo nenhum.
"""

import math
import re
from dataclasses import dataclass

from app.modules.ads.analysis import Insight
from app.modules.content.providers.templates import DISCLOSURE, starter_caption
from app.modules.content.schemas import ContentFields

# Ritmo da voz do sistema, com o respiro entre as falas.
CHARS_PER_SECOND, PAUSE = 14.5, 0.7
VISUAL_SECONDS, MAX_SCENE = 4, 10
SCREEN_LIMIT = 64
MAX_HASHTAGS = 10
STYLE = (
    "[Direção geral]\n"
    "Visual: comercial direto e hiper-realista, em formato vertical, com o produto como"
    " protagonista em todas as cenas. Use as fotos enviadas como referência e não mude cor,"
    " forma, marca nem escala do produto. Luz de estúdio ou natural, texturas reais, câmera"
    " estável, sem texto gerado na imagem. Falas em português do Brasil. Mantenha o aviso"
    " Publicidade na tela."
)
FROM_AD, SUGGESTED = "cadastro", "sugestão, confira antes de publicar"
HEADER = re.compile(r"^\[Cena (\d+) · (\d+) a (\d+) s · ([^\]\n]*)\][ \t]*$", re.MULTILINE)
CTAS = (
    "Toque no link e veja o anúncio completo.",
    "Confira todos os detalhes no link.",
    "Abra o link e veja se é para você.",
)
HOOKS = (
    "{problem}",
    "{name}: olha isto antes de escolher.",
    "Já viu {name} de perto?",
    "Está pesquisando {name}? Comece por aqui.",
)


@dataclass(frozen=True)
class Beat:
    title: str
    visual: str
    speech: str = ""
    screen: str = ""
    basis: str = SUGGESTED
    # 0 nunca sai; os demais entram, do menor para o maior, enquanto houver tempo.
    priority: int = 0

    @property
    def seconds(self) -> int:
        if not self.speech:
            return VISUAL_SECONDS
        return max(math.ceil(PAUSE + len(self.speech) / CHARS_PER_SECOND), 2)


def _sentence(text: str) -> str:
    text = text.rstrip(" .;")
    return text if text.endswith(("?", "!")) else f"{text}."


def _hook(insight: Insight, variant: int) -> str:
    text = HOOKS[variant % len(HOOKS)]
    return text.replace("{problem}", insight.niche.problem).replace("{name}", insight.name)


def _beats(insight: Insight, variant: int, target: int) -> list[Beat]:
    niche, name = insight.niche, insight.name
    hook, cta = _hook(insight, variant), CTAS[variant % len(CTAS)]
    demos = [
        Beat(
            "Demonstração",
            demo.visual,
            demo.speech if target > 15 else "",
            priority=priority,
        )
        for demo, priority in zip(niche.demos, (4, 10, 16), strict=True)
    ]
    features = []
    for number, feature in enumerate(insight.brief.features[:8]):
        benefit = insight.benefit_of(feature) if target > 15 else None
        features.append(
            Beat(
                "Característica",
                "plano fechado do detalhe citado, foco preciso, movimento lento de câmera",
                " ".join(filter(None, (_sentence(feature), benefit))),
                feature if len(feature) <= SCREEN_LIMIT else "",
                f"{FROM_AD}; o benefício é {SUGGESTED}" if benefit else FROM_AD,
                1 + 2 * number,
            )
        )
    doubts = [
        Beat(
            "Dúvida",
            "pessoa olha o produto com atenção; corte para o detalhe que responde",
            f"Ficou na dúvida sobre {doubt}? {answer}",
            priority=priority,
        )
        for (doubt, answer), priority in zip(niche.doubts, (8, 14), strict=True)
    ]
    first, second = niche.audience[:2]
    return [
        Beat(
            "Gancho",
            "abertura rápida, produto entra em quadro com luz de contorno e fundo desfocado",
            hook,
            hook if len(hook) <= SCREEN_LIMIT else "",
        ),
        Beat(
            "Produto",
            "produto no centro, giro lento, textura e acabamento em alta definição",
            f"Conheça {_sentence(name)}",
            name,
            FROM_AD,
        ),
        demos[0],
        *features[:4],
        Beat("Detalhe", "aproximação extrema da textura, sem fala, só trilha", priority=20),
        demos[1],
        Beat(
            "Para quem é",
            "duas situações de uso em sequência, com o produto sempre visível",
            f"Pode combinar com {first} e com {second}.",
            priority=6,
        ),
        *features[4:],
        Beat("Movimento", "o produto em câmera lenta, luz atravessa o quadro", priority=22),
        doubts[0],
        demos[2],
        doubts[1],
        Beat(
            "Antes de comprar",
            "o produto parado ao lado de um celular, fundo limpo",
            "Leia a descrição e confira o prazo de entrega e a política de devolução.",
            priority=12,
        ),
        Beat("Ambiente", "visão ampla do ambiente, produto em destaque no centro", priority=24),
        Beat("Assinatura", "produto parado, luz se fecha sobre ele", priority=26),
        Beat(
            "Chamada",
            "produto em destaque com espaço livre embaixo para o link",
            cta,
            "Confira no link",
        ),
    ]


def plan(insight: Insight, seconds: int, variant: int = 0) -> list[tuple[Beat, int]]:
    """As cenas, na ordem, com durações que somam exatamente o tempo pedido."""
    beats = _beats(insight, variant, seconds)
    kept = {number for number, beat in enumerate(beats) if beat.priority == 0}
    total = sum(beats[number].seconds for number in kept)
    for number in sorted(range(len(beats)), key=lambda n: beats[n].priority):
        if number not in kept and total + beats[number].seconds <= seconds:
            kept.add(number)
            total += beats[number].seconds
    chosen = [beats[number] for number in sorted(kept)]
    lengths = [beat.seconds for beat in chosen]
    # O tempo que sobra vira imagem: um segundo por cena, começando pelas mais curtas.
    while total < seconds:
        shortest = min(range(len(lengths)), key=lambda n: (lengths[n], n))
        if lengths[shortest] >= MAX_SCENE:
            break
        lengths[shortest] += 1
        total += 1
    return list(zip(chosen, lengths, strict=True))


def _scene(number: int, start: int, beat: Beat, seconds: int) -> str:
    lines = [
        f"[Cena {number} · {start} a {start + seconds} s · {beat.title}]",
        f"Visual: {beat.visual}.",
        f"Narração: {beat.speech}" if beat.speech else "",
        f"Texto na tela: {beat.screen}" if beat.screen else "",
        f"Base: {beat.basis}." if beat.speech else "",
    ]
    return "\n".join(filter(None, lines))


def _hashtags(insight: Insight) -> list[str]:
    _, tags = starter_caption(insight.brief, include_price=False, index=0)
    tags += [f"#{tag}" for tag in insight.niche.tags]
    return list(dict.fromkeys(tags))[:MAX_HASHTAGS]


def _caption(insight: Insight, variant: int) -> str:
    features, doubt = insight.brief.features[:6], insight.niche.doubts[0]
    if features:
        facts = "O anúncio informa:\n" + "\n".join(f"• {f.rstrip(' .;')}" for f in features)
    else:
        facts = "As informações completas estão na página do anúncio."
    benefits = "Por que olhar com carinho:\n" + "\n".join(
        f"• {benefit}" for benefit in insight.benefits[:4]
    )
    return "\n\n".join(
        (
            _hook(insight, variant),
            f"{insight.name}, {insight.place}.",
            facts,
            benefits,
            f"Antes de comprar, confira {doubt[0]}. {doubt[1]}",
            CTAS[variant % len(CTAS)],
            DISCLOSURE,
        )
    )


def description(insight: Insight, variant: int = 0) -> ContentFields:
    return ContentFields(
        title=f"Descrição: {insight.brief.name}"[:200],
        hook=_hook(insight, variant),
        cta=CTAS[variant % len(CTAS)],
        caption=_caption(insight, variant),
        hashtags=_hashtags(insight),
    )


def commercial(insight: Insight, seconds: int, variant: int = 0) -> ContentFields:
    scenes, start = [STYLE], 0
    for number, (beat, length) in enumerate(plan(insight, seconds, variant), start=1):
        scenes.append(_scene(number, start, beat, length))
        start += length
    return ContentFields(
        # Entre colchetes, o tempo não é lido como número do produto.
        title=f"[{seconds} s] Comercial: {insight.brief.name}"[:200],
        hook=_hook(insight, variant),
        script="\n\n".join(scenes),
        cta=CTAS[variant % len(CTAS)],
        caption=_caption(insight, variant),
        hashtags=_hashtags(insight),
    )


def read_scenes(script: str) -> list[tuple[int, str, str]]:
    """(segundos, texto na tela, narração) de cada cena, inclusive depois de editada à mão."""
    marks = list(HEADER.finditer(script))
    scenes = []
    ends = [mark.start() for mark in marks[1:]] + [len(script)]
    for mark, end in zip(marks, ends[: len(marks)], strict=True):
        block = script[mark.end() : end]
        found = dict(re.findall(r"^(Narração|Texto na tela): *(.*)$", block, re.MULTILINE))
        seconds = min(max(int(mark[3]) - int(mark[2]), 1), 30)
        scenes.append((seconds, found.get("Texto na tela", ""), found.get("Narração", "")))
    return scenes
