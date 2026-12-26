# Etapa 9C: assistentes de links da Shopee e do Mercado Livre

Uso em [produtos-e-links.md](produtos-e-links.md), "Gerar links de afiliado".

## O que as plataformas permitem

Pesquisa de dezembro de 2026. As páginas oficiais não puderam ser lidas por inteiro daqui; o que veio só de terceiros está marcado.

| | Shopee | Mercado Livre |
|---|---|---|
| Geração manual | Portal de afiliados (Link personalizado) e aplicativo (Link de Conversão) — *terceiros* | [Gerador de Links, só no computador](https://www.mercadolivre.com.br/l/afiliados-gere-seus-links) |
| Vários de uma vez | [Selecionando ofertas no portal, com CSV](https://affii.app/academy/en/affiliate-links) — *terceiros* | A página oficial fala em colar o link "do(s) produto(s)"; o limite não foi confirmado |
| API oficial | Existe, mas [depende de pedido e aprovação](https://eabot.com.br/guias/api-de-afiliados-shopee) — *terceiros* | Nenhuma encontrada para gerar link de afiliado |

**Decisão:** fluxo assistido nas duas. Nenhum código de API foi escrito. Para a Shopee, faltam: a aprovação na sua conta, as regras oficiais de uso e a sua autorização. A chave, se vier, exige antes o armazenamento cifrado da Etapa 9D.

## Banco: migração 0008

Só acrescenta a tabela `link_conversions`. Nada existente é alterado, e a aplicação não tem permissão de apagar linhas dela.

## Plano de volta

A volta remove os pedidos e o histórico de conversão. **Os links já gravados nos produtos continuam.** Faça uma cópia de segurança antes. Na pasta da 9C, um comando por vez:

```powershell
docker compose stop web api worker
```

```powershell
docker compose run --rm migrate alembic downgrade 0007
```

Depois, na pasta da 9B:

```powershell
docker compose up -d --build --wait
```

## Limitações

- Falta testar com links reais gerados nas suas contas.
- O formato do CSV que a Shopee baixa não foi confirmado. O sistema procura os links em qualquer coluna; se a linha não trouxer a página do produto em um formato aceito, vale a ordem.
- Um link curto não revela o produto. Quando só há a ordem, a conferência é sua.
- A validação é de formato: não prova que o link credita comissão.
