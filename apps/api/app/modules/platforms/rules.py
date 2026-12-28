"""Formatos de URL aceitos por plataforma.

Confere somente o formato. Nada aqui acessa a internet, então a validação não prova que a
página existe nem que o link credita comissão. Se uma plataforma mudar o padrão, ajuste aqui.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated
from urllib.parse import SplitResult, parse_qs, quote, urlsplit

from pydantic import AfterValidator

from app.core.types import CleanText

MAX_URL_LENGTH = 2048


class Platform(StrEnum):
    SHOPEE = "shopee"
    MERCADO_LIVRE = "mercado_livre"


class InvalidUrlError(ValueError):
    pass


def _parse(url: str) -> SplitResult:
    if len(url) > MAX_URL_LENGTH:
        raise InvalidUrlError(f"A URL passa de {MAX_URL_LENGTH} caracteres.")
    if not re.fullmatch(r"[\x21-\x7e]+", url) or any(char in url for char in "\\<>\"'`"):
        raise InvalidUrlError("A URL contém espaços ou caracteres não permitidos.")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise InvalidUrlError("URL inválida.") from exc
    if parts.scheme != "https":
        raise InvalidUrlError("A URL precisa começar com https://.")
    if not parts.hostname or parts.username is not None or port is not None:
        raise InvalidUrlError("URL inválida.")
    return parts


def check_url(url: str) -> None:
    """Só a forma: https, sem usuário, porta ou caracteres estranhos."""
    _parse(url)


# As versões para celular mostram as mesmas páginas.
MOBILE_HOSTS = {
    "m.shopee.com.br": "shopee.com.br",
    "m.mercadolivre.com.br": "www.mercadolivre.com.br",
    "produto.m.mercadolivre.com.br": "produto.mercadolivre.com.br",
}
# Links do botão "compartilhar" do aplicativo: levam ao anúncio, mas não dizem qual é.
SHARE_HOSTS = {"br.shp.ee", "shp.ee"}
STORE_ADDRESS = (
    r"(?<![\w@/.-])(?:[\w-]+\.)*"
    r"(?:shopee\.com\.br|shp\.ee|shope\.ee|mercadolivre\.com(?:\.br)?|meli\.la)/\S+"
)


def clean_url(text: str) -> str:
    """Tira o endereço de dentro do texto copiado e o deixa na forma que o cadastro usa.

    Só arruma a escrita; quem decide se o endereço é aceito são as regras abaixo.
    """
    found = re.search(r"https?://\S+", text, re.IGNORECASE)
    found = found or re.search(STORE_ADDRESS, text, re.IGNORECASE)
    if not found:
        return text
    # O ponto ou a vírgula no fim pertence à frase, não ao endereço.
    url = found[0].rstrip(".,;)")
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = f"https://{url}"
    # Letras com acento viram a forma com %; o que já está nela não muda.
    url = "".join(quote(char) if ord(char) > 126 else char for char in url)
    scheme, _, rest = url.partition("://")
    host, slash, path = rest.partition("/")
    host = host.lower()
    known = host in SHARE_HOSTS or any(
        host == name or host.endswith(f".{name}")
        for rules in RULES.values()
        for name in rules.hosts
    )
    if known:
        scheme = "https"
    return f"{scheme.lower()}://{MOBILE_HOSTS.get(host, host)}{slash}{path}"


StoreUrl = Annotated[CleanText, AfterValidator(clean_url)]


def _shopee_product(parts: SplitResult) -> str | None:
    if parts.hostname not in {"shopee.com.br", "www.shopee.com.br"}:
        return None
    match = re.search(r"-i\.(\d+)\.(\d+)/?$", parts.path) or re.fullmatch(
        r"(?:/universal-link)?/(?:product|opaanlp)/(\d+)/(\d+)/?", parts.path
    )
    return f"{match[1]}.{match[2]}" if match else None


def _mercado_livre_product(parts: SplitResult) -> str | None:
    if parts.hostname == "produto.mercadolivre.com.br":
        match = re.match(r"/MLB-?(\d+)(?:[-/]|$)", parts.path)
        return f"MLB{match[1]}" if match else None
    if parts.hostname in {"www.mercadolivre.com.br", "mercadolivre.com.br"}:
        # Página de catálogo (/p/) e de produto do vendedor (/up/) têm numeração própria.
        # Depois do código podem vir abas da mesma página, como a de vendedores (/s).
        match = re.search(r"/(?:p/(MLB\d+)|up/(MLBU\d+))(?:/|$)", parts.path)
        return (f"p/{match[1]}" if match[1] else match[2]) if match else None
    return None


def _is_shopee_affiliate(parts: SplitResult) -> bool:
    return parts.hostname in {"s.shopee.com.br", "shope.ee"} and bool(
        re.fullmatch(r"/[A-Za-z0-9]{4,40}/?", parts.path)
    )


def _is_mercado_livre_affiliate(parts: SplitResult) -> bool:
    host, path = parts.hostname, parts.path
    if host == "meli.la":
        return bool(re.fullmatch(r"/[A-Za-z0-9]{4,40}/?", path))
    if host.removeprefix("www.") not in {"mercadolivre.com", "mercadolivre.com.br"}:
        return False
    if re.fullmatch(r"/sec/[A-Za-z0-9]{4,40}/?", path):
        return True
    # Link completo do perfil de afiliado, que carrega a identificação da ferramenta.
    return bool(re.fullmatch(r"/social/[\w.-]+(?:/[\w.-]+)*/?", path)) and bool(
        parse_qs(parts.query).get("matt_tool")
    )


@dataclass(frozen=True)
class PlatformRules:
    label: str
    hosts: tuple[str, ...]
    product_id: Callable[[SplitResult], str | None]
    product_example: str
    is_affiliate: Callable[[SplitResult], bool]
    affiliate_example: str


RULES = {
    Platform.SHOPEE: PlatformRules(
        "Shopee",
        ("shopee.com.br", "shope.ee"),
        _shopee_product,
        "https://shopee.com.br/Nome-do-produto-i.123.456",
        _is_shopee_affiliate,
        "https://s.shopee.com.br/codigo",
    ),
    Platform.MERCADO_LIVRE: PlatformRules(
        "Mercado Livre",
        ("mercadolivre.com.br", "mercadolivre.com", "meli.la"),
        _mercado_livre_product,
        "https://produto.mercadolivre.com.br/MLB-123456-nome ou "
        "https://www.mercadolivre.com.br/nome/p/MLB123456",
        _is_mercado_livre_affiliate,
        "https://mercadolivre.com/sec/codigo ou https://meli.la/codigo",
    ),
}


def _explain_short_link(parts: SplitResult) -> None:
    if parts.hostname in SHARE_HOSTS:
        raise InvalidUrlError(
            "Este link curto do aplicativo da Shopee não diz qual é o produto. Abra-o no"
            " navegador e copie o endereço completo da página do anúncio."
        )


def product_external_id(platform: Platform, url: str) -> str:
    """Valida a URL do produto e devolve o identificador que ela contém."""
    rules = RULES[platform]
    parts = _parse(url)
    _explain_short_link(parts)
    external_id = rules.product_id(parts)
    if external_id is None and rules.is_affiliate(parts):
        raise InvalidUrlError(
            "Este é um link de afiliado e não diz qual é o produto. Use o endereço completo da"
            " página do anúncio."
        )
    if external_id is None:
        raise InvalidUrlError(
            f"Não parece uma página de produto: {rules.label}. Exemplo: {rules.product_example}"
        )
    return external_id


def validate_affiliate_url(platform: Platform, url: str) -> None:
    rules = RULES[platform]
    if not rules.is_affiliate(_parse(url)):
        raise InvalidUrlError(
            f"Não parece um link oficial de afiliado: {rules.label}. "
            f"Exemplo: {rules.affiliate_example}"
        )


@dataclass(frozen=True)
class RecognizedUrl:
    platform: Platform
    # Nulo nos links de afiliado: o endereço curto não diz qual é o produto.
    external_id: str | None

    @property
    def is_affiliate(self) -> bool:
        return self.external_id is None


def opaque_link(url: str) -> Platform | None:
    """A loja de um link curto, que leva ao anúncio sem dizer qual é. None nos demais."""
    parts = _parse(url)
    if parts.hostname in SHARE_HOSTS:
        return Platform.SHOPEE if parts.path.strip("/") else None
    return next((key for key, rules in RULES.items() if rules.is_affiliate(parts)), None)


def recognize_url(url: str) -> RecognizedUrl:
    """Descobre a plataforma e o tipo do endereço só pelo texto, sem abrir a página."""
    parts = _parse(url)
    _explain_short_link(parts)
    for platform, rules in RULES.items():
        if not any(parts.hostname == h or parts.hostname.endswith(f".{h}") for h in rules.hosts):
            continue
        if external_id := rules.product_id(parts):
            return RecognizedUrl(platform, external_id)
        if rules.is_affiliate(parts):
            return RecognizedUrl(platform, None)
        raise InvalidUrlError(
            f"É da plataforma {rules.label}, mas não é página de produto nem link de afiliado."
        )
    raise InvalidUrlError("Só são aceitos endereços da Shopee e do Mercado Livre.")
