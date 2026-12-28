"""Estilos do estúdio: o que cada um diz e mostra, em ordem.

As frases só apresentam o que está no cadastro ou convidam a conferir o anúncio. Nenhuma afirma
resultado, uso próprio ou opinião de terceiros; um teste passa todas pela verificação de
alegações da fábrica de conteúdo.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from app.modules.content.brief import Brief
from app.modules.platforms.rules import Platform

TEXT_LIMIT = 120
# Até aqui a informação cabe como destaque; acima, vira legenda.
HIGHLIGHT_LIMIT = 64


@dataclass(frozen=True)
class Beat:
    """Um momento do vídeo. text aparece na tela; a voz lê caption ou, sem ela, text."""

    text: str = ""
    caption: str = ""
    # De onde vem a imagem: product, clip, second, before ou after.
    source: str = "product"
    # 0 nunca sai; os demais entram, do menor para o maior, enquanto houver tempo.
    priority: int = 0


@dataclass(frozen=True)
class Story:
    brief: Brief
    name: str
    situation: str = ""
    include_price: bool = False
    other: Brief | None = None
    other_name: str = ""

    @property
    def place(self) -> str:
        return "na Shopee" if self.brief.platform is Platform.SHOPEE else "no Mercado Livre"

    def fill(self, text: str) -> str:
        # replace em vez de format: o nome do produto pode conter chaves.
        for mark, value in (
            ("{at}", self.place),
            ("{other}", self.other_name),
            ("{situation}", self.situation),
            ("{name}", self.name),
        ):
            text = text.replace(mark, value)
        return text


def say(text: str, priority: int = 0, source: str = "product") -> Beat:
    return Beat("", text, source, priority)


def show(text: str, priority: int = 0, source: str = "product") -> Beat:
    if len(text) > TEXT_LIMIT:
        return say(text, priority, source)
    return Beat(text, "", source, priority)


def _fact(text: str, priority: int, source: str = "product") -> Beat:
    text = text.rstrip(" .;")
    if len(text) <= HIGHLIGHT_LIMIT:
        return show(text, priority, source)
    return say(f"{text}.", priority, source)


def _features(story: Story, source: str = "product", first: int = 0) -> list[Beat]:
    """A primeira sempre fica; as outras entram conforme o tempo."""
    return [
        _fact(feature, first + number, source)
        for number, feature in enumerate(story.brief.features)
    ]


def _price(story: Story, priority: int = 1) -> list[Beat]:
    if not story.include_price or not story.brief.price:
        return []
    return [
        Beat(story.brief.price, f"Preço informado: {story.brief.price}.", priority=priority),
        say("O valor pode mudar: confira na página.", priority + 1),
    ]


def _checks() -> list[Beat]:
    return [
        say("Leia a descrição e veja se as medidas e o modelo atendem ao que você precisa.", 40),
        say("Confira também o prazo de entrega e a política de devolução.", 41),
    ]


def _benefits(story: Story) -> list[Beat]:
    return [
        show("O que o anúncio informa"),
        *_features(story),
        *_price(story, 3),
        *_checks(),
    ]


def _curiosity(story: Story) -> list[Beat]:
    return [
        show("A resposta está no anúncio"),
        *_features(story),
        *_price(story, 3),
        say(story.fill("O produto está {at}."), 20),
        *_checks(),
    ]


def _offer(story: Story) -> list[Beat]:
    price = story.brief.price or ""
    return [
        Beat(price, f"Preço informado no cadastro: {price}."),
        say("O valor pode mudar: confira na página antes de comprar."),
        *_features(story, first=1),
        *_checks(),
    ]


def _problem(story: Story) -> list[Beat]:
    return [
        show(story.fill("Uma opção para avaliar: {name}")),
        *_features(story),
        *_price(story, 3),
        say("Veja se atende ao que você precisa.", 2),
        *_checks(),
    ]


def _storytelling(story: Story) -> list[Beat]:
    opening = [show(story.situation)] if story.situation else []
    return [
        *opening,
        show(story.fill("A busca da vez: {name}")),
        say("Primeiro passo: ver o que o anúncio informa."),
        *_features(story),
        *_price(story, 3),
        say("Segundo passo: conferir o prazo de entrega e a política de devolução."),
        say("Último passo: decidir com calma."),
    ]


def _demo(story: Story) -> list[Beat]:
    return [
        show("Veja de perto", source="clip"),
        *(
            replace(beat, source="clip" if number % 2 == 0 else "product")
            for number, beat in enumerate(_features(story))
        ),
        *_price(story, 3),
        *_checks(),
    ]


def _comparison(story: Story) -> list[Beat]:
    other = story.other
    beats = [
        Beat(f"{story.name}: {story.brief.price or ''}", priority=0),
        Beat(f"{story.other_name}: {other.price or ''}", source="second"),
        say("São os preços informados no cadastro. Confira os valores atuais."),
    ]
    pairs = max(len(story.brief.features), len(other.features))
    for number in range(pairs):
        for name, features, source in (
            (story.name, story.brief.features, "product"),
            (story.other_name, other.features, "second"),
        ):
            if number < len(features):
                # As duas informações do par entram ou saem quase juntas.
                beats.append(show(f"{name}: {features[number].rstrip(' .;')}", number + 1, source))
    return [*beats, say("A escolha depende do que você precisa.")]


def _before_after(story: Story) -> list[Beat]:
    return [
        Beat("Antes", "Este é o registro de antes.", "before"),
        Beat("Depois", "E este é o registro de depois.", "after"),
        say("É um caso documentado: o seu pode ser diferente.", 0, "after"),
        *_features(story, first=1),
        *_price(story, 3),
        *_checks(),
    ]


def _unboxing(story: Story) -> list[Beat]:
    return [
        say("Esta é uma simulação, feita com as informações do anúncio."),
        show("O que o anúncio informa"),
        *_features(story),
        *_price(story, 3),
        *_checks(),
    ]


@dataclass(frozen=True)
class Style:
    key: str
    label: str
    description: str
    template: str
    hooks: tuple[str, ...]
    middle: Callable[[Story], list[Beat]]
    hook_source: str = "product"
    min_features: int = 1
    # O que a pessoa precisa informar: situation, compare, evidence ou clip.
    needs: str | None = None


CTAS = (
    "Confira o anúncio completo no link.",
    "Abra o link e veja todos os detalhes.",
    "Salve para ver depois e confira o link.",
    "Compare com outras opções e confira o link.",
    "Leia o anúncio no link antes de decidir.",
)

STYLES = {
    style.key: style
    for style in (
        Style(
            "benefits",
            "Lista de benefícios",
            "As características do produto, uma por cena, em ritmo rápido.",
            "impact",
            (
                "{name}: o que você precisa saber",
                "Está pesquisando {name}? Comece por aqui",
                "Antes de comprar {name}, veja isto",
                "{name}, direto ao ponto",
                "Um resumo rápido de {name}",
            ),
            _benefits,
            min_features=2,
        ),
        Style(
            "problem_solution",
            "Problema e solução",
            "Parte de uma situação que você descreve e apresenta o produto como opção.",
            "fullscreen",
            (
                "{situation}",
                "Já passou por isto? {situation}",
                "Pense nesta situação: {situation}",
                "Para quem vive isto: {situation}",
                "E quando acontece? {situation}",
            ),
            _problem,
            needs="situation",
        ),
        Style(
            "curiosity",
            "Curiosidade",
            "Abre com uma pergunta e responde com o que está no anúncio.",
            "impact",
            (
                "Você sabe o que o anúncio de {name} informa?",
                "O que está escrito no anúncio de {name}",
                "Repare nisto antes de escolher {name}",
                "{name}: o detalhe está na descrição",
                "Quer entender {name} em poucos segundos?",
            ),
            _curiosity,
        ),
        Style(
            "offer",
            "Oferta",
            "Destaca o preço informado. Não fala em desconto nem em prazo.",
            "impact",
            (
                "Quanto custa {name}?",
                "Olha o preço informado de {name}",
                "{name}: veja o valor informado",
                "Pesquisando o preço de {name}?",
                "Antes de comprar {name}, veja o valor",
            ),
            _offer,
            min_features=0,
        ),
        Style(
            "storytelling",
            "Storytelling comercial",
            "Conta o caminho de quem pesquisa o produto, sem inventar personagem nem relato.",
            "fullscreen",
            (
                "Toda compra começa com uma dúvida",
                "Tudo começa com uma busca",
                "Uma escolha, três passos",
                "Como escolher {name} sem pressa",
                "O caminho até decidir por {name}",
            ),
            _storytelling,
        ),
        Style(
            "demo",
            "Demonstração do produto",
            "Usa os seus vídeos do produto como cena principal.",
            "fullscreen",
            (
                "Veja {name} em vídeo",
                "{name} de perto",
                "Olha como é {name}",
                "{name}: repare nos detalhes",
                "Um olhar de perto em {name}",
            ),
            _demo,
            hook_source="clip",
            needs="clip",
        ),
        Style(
            "comparison",
            "Comparação",
            "Dois produtos cadastrados, lado a lado, só com os dados informados.",
            "night",
            (
                "{name} ou {other}?",
                "Em dúvida entre {name} e {other}?",
                "{name} e {other}: compare os dados",
                "Duas opções: {name} e {other}",
                "Veja {name} e {other} antes de escolher",
            ),
            _comparison,
            needs="compare",
        ),
        Style(
            "before_after",
            "Antes e depois",
            "Só com registro verdadeiro: exige duas mídias com comprovante e a sua confirmação.",
            "night",
            (
                "Antes e depois: {name}",
                "O registro de antes e depois com {name}",
                "Compare: antes e depois",
                "Dois registros, um produto: {name}",
                "{name}: veja os dois registros",
            ),
            _before_after,
            hook_source="before",
            min_features=0,
            needs="evidence",
        ),
        Style(
            "unboxing",
            "Unboxing simulado",
            "Apresenta o produto como se a caixa fosse aberta, com o aviso fixo “Simulação”.",
            "night",
            (
                "Simulação: abrindo a caixa de {name}",
                "Simulação de unboxing: {name}",
                "Simulação: o que esperar de {name}",
                "{name}: simulação de abertura da caixa",
                "Simulação: conheça {name}",
            ),
            _unboxing,
            min_features=2,
        ),
    )
}


def hook(style: Style, story: Story, index: int) -> Beat:
    text = story.fill(style.hooks[index % len(style.hooks)])
    return show(text, source=style.hook_source)


def write(style: Style, story: Story, index: int) -> list[Beat]:
    """O roteiro completo da versão, do gancho à chamada, ainda sem cortar pelo tempo."""
    return [hook(style, story, index), *style.middle(story), show(CTAS[index % len(CTAS)])]
