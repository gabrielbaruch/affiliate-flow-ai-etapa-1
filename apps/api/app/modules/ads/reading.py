"""O que dá para saber só com o texto do link e o que a pessoa colou. Não abre nenhuma página."""

import re
from urllib.parse import unquote, urlsplit

from app.core.types import fold
from app.modules.ads.knowledge import find_traits
from app.modules.content.claims import find_personal_claims

MAX_NAME, MAX_FEATURE, MAX_FEATURES = 200, 200, 20
SHORT_NAME = 40
# O Mercado Livre tira os acentos do endereço. Só palavras sem outra leitura possível.
ACCENTS = {
    "agua": "água", "aluminio": "alumínio", "audio": "áudio", "automatico": "automático",
    "bebe": "bebê", "calca": "calça", "ceramica": "cerâmica", "dobravel": "dobrável",
    "eletrica": "elétrica", "eletrico": "elétrico", "eletronico": "eletrônico",
    "lampada": "lâmpada", "luminaria": "luminária", "magnetico": "magnético",
    "maquina": "máquina", "oculos": "óculos",
    "organizacao": "organização", "pelicula": "película", "portatil": "portátil",
    "relogio": "relógio", "ruido": "ruído", "tenis": "tênis",
    "termica": "térmica", "termico": "térmico", "tripe": "tripé", "video": "vídeo",
    "ajustavel": "ajustável", "recarregavel": "recarregável", "impermeavel": "impermeável",
}  # fmt: skip
UNITS = (
    r"\d+(?:[.,]\d+)?(?:"
    r"(?:ml|l|g|kg|mg|cm|mm|m|w|v|mah|gb|tb|hz|mp|h)"
    r"|\s(?:ml|kg|mg|cm|mm|mah|gb|tb|hz|mp|litros?|polegadas|horas|pecas|peças|unidades))\b"
)
# O que é propaganda ou logística no nome do anúncio, não nome do produto.
NOISE = re.compile(
    r"\b(?:promocao|oferta|envio imediato|pronta entrega|frete gratis|lancamento|novo|nova|"
    r"original|atacado|barato|brasil|nf|nota fiscal)\b"
)
CONNECTORS = {"de", "da", "do", "das", "dos", "para", "com", "sem", "e", "em", "a", "o", "por"}
LABELED = re.compile(r"^[^\W\d_][^:.!?]{1,40}:\s*\S")
BULLET = re.compile(r"^\s*(?:[-*•·✓✔–]|\d+[.)])\s+")
# Pedido para o anúncio, não dado do produto.
REQUEST = re.compile(
    r"^(?:quero|queria|focar|foco|faca|fazer|usar|use|falar|fale|destacar|destaque|mostrar|mostre|"
    r"preciso|gostaria|evitar|evite|nao )\b"
)


def name_from_url(url: str) -> str | None:
    """O nome que a loja escreve no endereço. None quando ele traz só o código."""
    parts = urlsplit(url)
    path = unquote(parts.path, errors="ignore").strip("/")
    if parts.hostname and parts.hostname.endswith("shopee.com.br"):
        match = re.search(r"(?:^|/)([^/]+)-i\.\d+\.\d+$", path)
    elif parts.hostname == "produto.mercadolivre.com.br":
        match = re.match(r"MLB-?\d+-(.+?)(?:-?_JM.*)?$", path)
    else:
        match = re.match(r"([^/]+)/(?:p|up)/", path)
    if not match:
        return None
    text = "".join(char if char.isprintable() else " " for char in match[1].replace("-", " "))
    words = text.split()
    if "mercadolivre" in (parts.hostname or ""):
        words = [ACCENTS.get(word.lower(), word) for word in words]
    name = " ".join(words)[:MAX_NAME].strip(" .,_")
    if len(name) < 3 or not re.search(r"[^\W\d_]{2}", name):
        return None
    return name[0].upper() + name[1:]


def commercial_name(name: str) -> str:
    """O começo do nome do anúncio, curto o bastante para falar. Nenhuma palavra é acrescentada."""
    words, size = [], 0
    for word in name.split():
        if NOISE.fullmatch(fold(word)):
            continue
        if words and size + 1 + len(word) > SHORT_NAME:
            break
        words.append(word)
        size += len(word) + (len(words) > 1)
    while len(words) > 1 and fold(words[-1]) in CONNECTORS:
        words.pop()
    return " ".join(words)[:60] or name[:60]


def features_from_name(name: str) -> list[str]:
    found = [trait.label for trait in find_traits(name)]
    found += [match[0] for match in re.finditer(rf"(?<![\w.,]){UNITS}", name, re.IGNORECASE)]
    return list(dict.fromkeys(found))


def features_from_text(text: str) -> list[str]:
    """Linhas de uma lista copiada do anúncio.

    Uma frase solta é observação, não característica: ela não pode ir parar na boca do narrador.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    found = []
    for raw in lines:
        line = BULLET.sub("", raw).strip(" \t.;")
        # Descrições copiadas costumam vir em linhas curtas, sem marcador.
        short = len(lines) >= 3 and len(line) <= 80 and not raw.rstrip().endswith((".", "!", "?"))
        listed = BULLET.match(raw) or LABELED.match(line) or short
        if not listed or REQUEST.match(fold(line)) or not 2 <= len(line) <= MAX_FEATURE:
            continue
        line = " ".join(line.split())
        if not find_personal_claims(line):
            found.append(line)
    return list(dict.fromkeys(found))[:MAX_FEATURES]
