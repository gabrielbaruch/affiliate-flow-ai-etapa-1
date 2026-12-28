from dataclasses import dataclass

from app.modules.platforms.rules import Platform
from app.modules.products.models import Product
from app.modules.products.scoring import format_br

PLATFORM_NAMES = {Platform.SHOPEE: "Shopee", Platform.MERCADO_LIVRE: "Mercado Livre"}


@dataclass(frozen=True)
class Brief:
    """Tudo o que um provedor pode saber sobre o produto.

    Só fatos informados pelo usuário e que podem ser publicados. Comissão e observações
    internas ficam de fora de propósito.
    """

    name: str
    platform: Platform
    category: str | None
    # Nulo quando o preço não foi informado.
    price: str | None
    features: tuple[str, ...]

    @property
    def platform_name(self) -> str:
        return PLATFORM_NAMES[self.platform]

    @property
    def facts(self) -> str:
        return "\n".join(
            filter(None, (self.name, self.platform_name, self.category, self.price, *self.features))
        )


def build_brief(product: Product) -> Brief:
    return Brief(
        name=product.name,
        platform=Platform(product.platform),
        category=product.category.name if product.category else None,
        price=f"R$ {format_br(product.price)}" if product.price is not None else None,
        features=tuple(product.features),
    )
