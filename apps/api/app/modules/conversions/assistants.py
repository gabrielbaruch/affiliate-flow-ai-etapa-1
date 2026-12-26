"""O que o painel orienta em cada programa oficial de afiliados.

Só texto e endereços: nada aqui acessa as plataformas, guarda senha ou usa a sessão do navegador.
Um gerador automático só pode entrar por API oficial, com acesso aprovado e autorização.
"""

from dataclasses import dataclass

from app.modules.platforms.rules import Platform


@dataclass(frozen=True)
class Assistant:
    platform: Platform
    portal_url: str
    portal_label: str
    steps: tuple[str, ...]
    batch_note: str
    # Por que a geração automática está desligada.
    automatic_unavailable_reason: str


ASSISTANTS = {
    Platform.SHOPEE: Assistant(
        platform=Platform.SHOPEE,
        portal_url="https://affiliate.shopee.com.br/",
        portal_label="Portal de Afiliados da Shopee",
        steps=(
            "Copie o endereço do produto.",
            "Abra o portal e entre com a sua conta. No computador, procure Link personalizado;"
            " no aplicativo da Shopee, a área de afiliados tem Link de Conversão.",
            "Cole o endereço, gere o link e copie o resultado.",
            "Cole aqui o link gerado, que começa com s.shopee.com.br.",
        ),
        batch_note="Converta vários de uma vez só se o portal oferecer essa opção à sua conta."
        " O Sub_id preenchido lá vale para todos os links gerados juntos.",
        automatic_unavailable_reason="A API de afiliados da Shopee depende de pedido e aprovação"
        " na sua conta. Faltam a aprovação, as regras oficiais de uso e a sua autorização.",
    ),
    Platform.MERCADO_LIVRE: Assistant(
        platform=Platform.MERCADO_LIVRE,
        portal_url="https://www.mercadolivre.com.br/afiliados/linkbuilder",
        portal_label="Gerador de links do Mercado Livre",
        steps=(
            "Copie o endereço do produto.",
            "Abra o gerador no computador e entre com a sua conta de afiliado."
            " Ele não funciona no celular.",
            "Cole o endereço, clique em Gerar e copie o resultado.",
            "Cole aqui o link gerado, que começa com meli.la ou mercadolivre.com/sec.",
        ),
        batch_note="Se o gerador aceitar vários endereços, cole todos e traga os links"
        " na mesma ordem.",
        automatic_unavailable_reason="Não há API oficial conhecida que gere link de afiliado"
        " do Mercado Livre.",
    ),
}
