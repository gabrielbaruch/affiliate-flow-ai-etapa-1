"""Alerta sobre trechos que o cadastro do produto não sustenta.

É uma lista de expressões, não uma leitura do sentido do texto: reduz o risco, mas não
substitui a revisão de quem publica. Uma expressão presente nos fatos do produto é aceita;
relatos e depoimentos são barrados antes, ao cadastrar as características.
"""

import re
import unicodedata
from enum import StrEnum

from pydantic import BaseModel

from app.core.types import fold


class IssueKind(StrEnum):
    EXPERIENCE = "experience"
    TESTIMONIAL = "testimonial"
    CLAIM = "claim"
    NUMBER = "number"
    DISCLOSURE = "disclosure"


class Issue(BaseModel):
    kind: IssueKind
    field: str
    excerpt: str
    message: str


MESSAGES = {
    IssueKind.EXPERIENCE: "Sugere experiência própria de uso.",
    IssueKind.TESTIMONIAL: "Sugere depoimento ou opinião de outras pessoas.",
    IssueKind.CLAIM: "Afirmação que não está nas características do produto.",
    IssueKind.NUMBER: "Número que não está no cadastro do produto.",
    IssueKind.DISCLOSURE: "Falta avisar que é publicidade ou que o link é de afiliado.",
}

# Escritas sem acento e em minúsculas, como o texto comparado.
PATTERNS = {
    IssueKind.EXPERIENCE: re.compile(
        r"\b(?:testei|testamos|usei|usamos|experimentei|comprei|"
        r"(?:eu|ja) uso|uso (?:todo|todos|toda|ha|desde|sempre|muito)|"
        r"(?:venho|estou|estamos) usando|minha experiencia|na minha opiniao|"
        r"gostei|amei|adorei|aprovei|meu favorito|minha favorita|(?:eu |super )?recomendo|"
        r"(?:chegou|recebi) (?:aqui )?em casa)\b"
    ),
    IssueKind.TESTIMONIAL: re.compile(
        r"\b(?:(?:clientes?|compradore?s?|compradoras?|pessoas|gente|todo mundo|"
        r"quem (?:usa|usou|comprou|ja comprou|ja usou|testou))\b[^.!?\n]{0,30}?"
        r"\b(?:diz|dizem|disse|disseram|ama|amam|amou|amaram|ador\w+|aprov\w+|recomend\w+|"
        r"elogi\w+|gost\w+)|depoimentos?|(?:cinco|\d+) estrelas|mais vendid[oa]s?|"
        r"sucesso de vendas|queridinh[oa]s?|virali\w+)\b"
    ),
    IssueKind.CLAIM: re.compile(
        r"\b(?:[oa]s? melhor(?:es)?|melhor (?:do|da|preco|custo|opcao|escolha)|menor preco|"
        r"mais barat[oa]s?|garantid[oa]s?|(?:com|tem) garantia|frete gratis|entrega rapida|"
        r"promocao|desconto|em oferta|ultimas unidades|(?:por )?tempo limitado|"
        r"imperdive(?:l|is)|(?:alta|otima|excelente) qualidade|premium|origina(?:l|is)|"
        r"certificad[oa]s?|dura(?:vel|veis)|resistentes?|a prova d[e'’]? ?agua|"
        r"economiz\w+|cura|curam|emagrec\w+|exclusiv[oa]s?|perfeit[oa]s?|"
        r"incrive(?:l|is)|vale (?:muito )?a pena)\b"
    ),
}
DISCLOSURE = re.compile(r"\b(?:publi|publicidade|parceria paga|afiliad[oa]s?|linkdeafiliado)\b")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# Marcações de cena e numeração de lista não são afirmações sobre o produto.
STRUCTURE = re.compile(r"^\[[^\]\n]*\]|^\s*\d+[.)]\s", re.MULTILINE)

TEXT_FIELDS = ("title", "hook", "script", "cta", "caption")


def _fold_keeping_positions(text: str) -> str:
    return "".join(folded if len(folded := fold(char)) == 1 else char for char in text)


def _blank_structure(text: str) -> str:
    return STRUCTURE.sub(lambda match: " " * len(match[0]), text)


def find_issues(texts: dict[str, str], hashtags: list[str], facts: str) -> list[Issue]:
    known = fold(facts)
    known_numbers = set(NUMBER.findall(known))
    issues: list[Issue] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: IssueKind, field: str, excerpt: str) -> None:
        if (field, excerpt.lower()) not in seen:
            seen.add((field, excerpt.lower()))
            issues.append(Issue(kind=kind, field=field, excerpt=excerpt, message=MESSAGES[kind]))

    for field, raw in texts.items():
        text = unicodedata.normalize("NFC", raw)
        folded = _fold_keeping_positions(text)
        for kind, pattern in PATTERNS.items():
            for match in pattern.finditer(folded):
                if re.search(rf"\b{re.escape(match[0])}\b", known):
                    continue
                add(kind, field, text[match.start() : match.end()])
        for number in NUMBER.findall(_blank_structure(folded)):
            if number not in known_numbers:
                add(IssueKind.NUMBER, field, number)

    published = fold(" ".join((texts.get("caption", ""), *(tag.lstrip("#") for tag in hashtags))))
    if not DISCLOSURE.search(published):
        add(IssueKind.DISCLOSURE, "caption", "")
    return issues


def find_personal_claims(text: str) -> str | None:
    """Primeiro trecho de experiência ou depoimento; usado ao cadastrar características."""
    folded = _fold_keeping_positions(unicodedata.normalize("NFC", text))
    for kind in (IssueKind.EXPERIENCE, IssueKind.TESTIMONIAL):
        if match := PATTERNS[kind].search(folded):
            return match[0]
    return None
