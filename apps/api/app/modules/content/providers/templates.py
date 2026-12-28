"""Roteiros locais por modelos de texto: sem IA, sem internet e sem credencial.

As frases só apresentam o que está no Brief ou convidam a conferir o anúncio. Nenhuma afirma
qualidade, resultado, uso próprio ou opinião de terceiros; um teste verifica todas.
"""

import re
from collections.abc import Callable

from app.core.types import fold
from app.modules.content.brief import Brief
from app.modules.content.providers.base import GenerationRequest, ModelInfo, Tone
from app.modules.content.schemas import ContentFields
from app.modules.platforms.rules import Platform

MAX_FEATURES_IN_SCRIPT = 6
MAX_FEATURES_IN_CAPTION = 4
STARTER_HASHTAGS = 5
DISCLOSURE = (
    "Publicidade: contém link de afiliado. Posso receber comissão pelas compras feitas por ele."
)

# Os tamanhos 7, 5, 4 e 3 não têm divisor comum: 420 combinações antes de repetir.
HOOKS = {
    Tone.DIRECT: (
        "{name}: veja as informações antes de decidir.",
        "Está pesquisando {name}? Comece por aqui.",
        "O que o anúncio informa sobre {name}.",
        "{name}, direto ao ponto.",
        "Antes de comprar {name}, confira estes detalhes.",
        "Resumo rápido: {name}.",
        "Um olhar objetivo sobre {name}.",
    ),
    Tone.RELAXED: (
        "Oi! Bora conhecer {name}?",
        "Pausa rápida no feed: {name}.",
        "Se {name} está na sua lista, vem ver.",
        "Adivinha o que vamos ver hoje: {name}.",
        "Chega mais: {name}, sem enrolação.",
        "Para tudo e olha isto: {name}.",
        "Você sabe o que o anúncio diz sobre {name}?",
    ),
}
CTAS = {
    Tone.DIRECT: (
        "Acesse o link e confira preço, prazo e avaliações na página.",
        "Leia o anúncio completo pelo link antes de decidir.",
        "Abra o link e compare com outras opções.",
        "Veja todos os detalhes no link.",
        "Salve este conteúdo e confira o anúncio quando puder.",
    ),
    Tone.RELAXED: (
        "Corre no link e dá uma olhada no anúncio.",
        "O link está por aqui: espia com calma antes de decidir.",
        "Manda para quem está procurando e confere o link.",
        "Salva para ver depois e passa no link quando der.",
        "Ficou com dúvida? O anúncio completo está no link.",
    ),
}
CAPTION_OPENINGS = (
    "{name} {at_platform}.",
    "Anote aí: {name}.",
    "Produto de hoje: {name}.",
    "Para quem está pesquisando: {name}.",
)
FEATURE_INTROS = (
    "O anúncio informa:",
    "Segundo o anúncio:",
    "Informações que estão no anúncio:",
)
NO_FEATURES = "As informações completas estão na página do anúncio."
STOPWORDS = {"para", "com", "sem", "mais", "kit", "cor", "dos", "das", "por", "unidades"}


def _sentence(text: str) -> str:
    return text.rstrip(" .;") + "."


def _scene(title: str, visual: str, *speech: str) -> str:
    lines = " ".join(filter(None, speech))
    return f"[{title}]\nVisual: {visual}\nNarração: {lines}"


class _Writer:
    """Monta um texto a partir do Brief e da posição da variação."""

    def __init__(self, brief: Brief, request: GenerationRequest, index: int) -> None:
        self.brief = brief
        self.at_platform = "na Shopee" if brief.platform is Platform.SHOPEE else "no Mercado Livre"
        self.hook = self._pick(HOOKS[request.tone], index)
        self.cta = self._pick(CTAS[request.tone], index)
        self.caption_opening = self._pick(CAPTION_OPENINGS, index)
        self.feature_intro = self._pick(FEATURE_INTROS, index)
        self.price = (
            f"Preço informado: {brief.price}. Confira o valor atual antes de comprar."
            if request.include_price and brief.price
            else ""
        )

    def _pick(self, options: tuple[str, ...], index: int) -> str:
        text = options[index % len(options)]
        # replace em vez de format: o nome do produto pode conter chaves.
        return text.replace("{at_platform}", self.at_platform).replace("{name}", self.brief.name)

    def feature_list(self, limit: int) -> str:
        features = self.brief.features[:limit]
        if not features:
            return NO_FEATURES
        return f"{self.feature_intro} {_sentence('; '.join(f.rstrip(' .;') for f in features))}"

    def introduction(self) -> str:
        category = f"Categoria: {self.brief.category}. " if self.brief.category else ""
        return f"{category}Disponível para consulta {self.at_platform}."

    def caption(self) -> str:
        blocks = [
            self.caption_opening,
            self.feature_list(MAX_FEATURES_IN_CAPTION),
            self.price,
            self.cta,
            DISCLOSURE,
        ]
        return "\n\n".join(filter(None, blocks))

    def hashtags(self) -> list[str]:
        words = [
            word
            for word in re.findall(r"[a-z]{3,}", fold(self.brief.name))
            if word not in STOPWORDS
        ]
        category = "".join(re.findall(r"[a-z0-9]+", fold(self.brief.category or "")))
        tags = ["publi", "linkdeafiliado", self.brief.platform.value.replace("_", "")]
        tags += [tag for tag in (category, *words[:3]) if re.fullmatch(r"[a-z]\w{1,48}", tag)]
        return [f"#{tag}" for tag in dict.fromkeys(tags)]


def starter_caption(brief: Brief, *, include_price: bool, index: int) -> tuple[str, list[str]]:
    """Legenda e hashtags para um rascunho que ainda não tem texto. A pessoa revisa depois."""
    writer = _Writer(brief, GenerationRequest("", Tone.DIRECT, include_price, 1, index), index)
    return writer.caption(), writer.hashtags()[:STARTER_HASHTAGS]


def _presentation(w: _Writer) -> str:
    return "\n\n".join(
        (
            _scene("Cena 1 · abertura", "nome do produto na tela.", w.hook),
            _scene("Cena 2 · produto", "o produto ou uma mídia autorizada.", w.introduction()),
            _scene(
                "Cena 3 · informações",
                "as informações escritas na tela.",
                w.feature_list(MAX_FEATURES_IN_SCRIPT),
                w.price,
            ),
            _scene("Cena 4 · chamada", "indicação de onde está o link.", w.cta),
        )
    )


def _feature_by_feature(w: _Writer) -> str:
    features = w.brief.features[:MAX_FEATURES_IN_SCRIPT]
    scenes = [_scene("Cena 1 · abertura", "nome do produto na tela.", w.hook, w.feature_intro)]
    scenes += [
        _scene(
            f"Cena {number} · característica",
            "detalhe do produto relacionado a esta informação.",
            _sentence(feature),
        )
        for number, feature in enumerate(features, start=2)
    ]
    scenes.append(
        _scene(
            f"Cena {len(features) + 2} · chamada",
            "indicação de onde está o link.",
            w.price,
            w.cta,
        )
    )
    return "\n\n".join(scenes)


def _questions(w: _Writer) -> str:
    return "\n\n".join(
        filter(
            None,
            (
                _scene("Cena 1 · abertura", "nome do produto na tela.", w.hook),
                _scene(
                    "Cena 2 · pergunta",
                    "a pergunta escrita na tela.",
                    "O que o anúncio informa?",
                    _sentence("; ".join(w.brief.features[:MAX_FEATURES_IN_SCRIPT])),
                ),
                _scene(
                    "Cena 3 · pergunta",
                    "a página do anúncio.",
                    "Onde encontrar?",
                    f"O anúncio está {w.at_platform}.",
                ),
                w.price
                and _scene(
                    "Cena 4 · pergunta", "o preço escrito na tela.", "Quanto custa?", w.price
                ),
                _scene("Cena final · chamada", "indicação de onde está o link.", w.cta),
            ),
        )
    )


def _checklist(w: _Writer) -> str:
    return "\n\n".join(
        (
            _scene("Cena 1 · abertura", "nome do produto na tela.", w.hook),
            _scene(
                "Cena 2 · anúncio",
                "a página do anúncio.",
                "Leia a descrição e veja se as medidas e o modelo atendem ao que você precisa.",
            ),
            _scene(
                "Cena 3 · compra",
                "os pontos escritos na tela.",
                "Confira o prazo de entrega, as avaliações e a política de devolução.",
                w.price,
            ),
            _scene("Cena 4 · chamada", "indicação de onde está o link.", w.cta),
        )
    )


def _stories(w: _Writer) -> str:
    return "\n\n".join(
        (
            f"[Story 1]\nTexto na tela: {w.hook}",
            f"[Story 2]\nTexto na tela: {w.feature_list(3)}",
            "\n".join(filter(None, ("[Story 3]", f"Texto na tela: {w.cta}", w.price)))
            + "\nColoque a figurinha de link e o aviso de publicidade.",
        )
    )


# chave: (nome, descrição, mínimo de características, função)
MODELS: dict[str, tuple[str, str, int, Callable[[_Writer], str]]] = {
    "presentation": (
        "Apresentação rápida",
        "Vídeo curto em quatro cenas.",
        0,
        _presentation,
    ),
    "features": (
        "Uma característica por cena",
        "Vídeo curto que mostra cada informação separadamente.",
        2,
        _feature_by_feature,
    ),
    "questions": (
        "Perguntas e respostas",
        "Vídeo curto que responde o que é, onde está e quanto custa.",
        1,
        _questions,
    ),
    "checklist": (
        "O que conferir antes de comprar",
        "Vídeo curto com cuidados de compra. Não depende de características.",
        0,
        _checklist,
    ),
    "stories": ("Sequência de stories", "Três telas com texto curto.", 0, _stories),
}


class TemplateProvider:
    key = "templates"
    label = "Modelos locais"

    def models(self, brief: Brief) -> list[ModelInfo]:
        return [
            ModelInfo(
                key,
                label,
                description,
                None
                if len(brief.features) >= minimum
                else f"Cadastre ao menos {minimum} característica(s) no produto.",
            )
            for key, (label, description, minimum, _) in MODELS.items()
        ]

    def generate(self, brief: Brief, request: GenerationRequest) -> list[ContentFields]:
        label, _, _, build = MODELS[request.model]
        drafts = []
        for index in range(request.offset, request.offset + request.count):
            writer = _Writer(brief, request, index)
            drafts.append(
                ContentFields(
                    title=f"{label}: {brief.name}"[:200],
                    hook=writer.hook,
                    script=build(writer),
                    cta=writer.cta,
                    caption=writer.caption(),
                    hashtags=writer.hashtags(),
                )
            )
        return drafts
