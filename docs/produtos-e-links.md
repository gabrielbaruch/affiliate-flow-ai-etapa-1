# Produtos e links de afiliados

Tudo é digitado ou enviado por você. O sistema não abre as URLs, não busca preço, comissão ou imagem e não gera links.

## Produto

| Campo | Regra |
|---|---|
| Nome | 2 a 200 caracteres |
| Plataforma | Shopee ou Mercado Livre; não muda depois do cadastro |
| URL do produto | Formato da plataforma escolhida. O mesmo anúncio não pode ser cadastrado duas vezes |
| Preço | Obrigatório, maior que zero, até 2 casas decimais |
| Comissão | Opcional, de 0 a 100%. Vazia significa "não informada" e nunca é preenchida pelo sistema |
| Características | Opcionais, até 20. Copie só o que está no anúncio; relato de uso e depoimento são recusados. São os únicos atributos usados nos textos gerados |
| Categoria, observações | Opcionais. As observações são internas e nunca entram nos textos |

Excluir é sempre reversível: o produto sai das listas e pode ser restaurado pelo filtro **Situação: Excluídos**. Uma categoria em uso não pode ser excluída.

## Formatos de URL aceitos

| Plataforma | Produto | Link de afiliado |
|---|---|---|
| Shopee | `shopee.com.br/nome-i.LOJA.ITEM`, `shopee.com.br/product/LOJA/ITEM` | `s.shopee.com.br/codigo`, `shope.ee/codigo` |
| Mercado Livre | `produto.mercadolivre.com.br/MLB-...`, `www.mercadolivre.com.br/.../p/MLB...`, `.../up/MLBU...` | `mercadolivre.com/sec/codigo`, `meli.la/codigo`, `www.mercadolivre.com.br/social/...` com `matt_tool` |

Só `https`. A validação é de **formato**: não garante que a página existe nem que o link credita a sua comissão. Por isso, ao cadastrar ou trocar um link, você confirma que o gerou no programa oficial.

As regras ficam em `apps/api/app/modules/platforms/rules.py`. Se um link legítimo for recusado, é ali que se ajusta.

## Pontuação comercial

De 0 a 100. É a soma de quatro partes, todas visíveis na página do produto:

| Parte | Máximo | Cálculo |
|---|---|---|
| Ganho por venda | 45 | preço × comissão, proporcional até R$ 30,00 |
| Taxa de comissão | 25 | proporcional até 15% |
| Pronto para divulgar | 20 | link oficial 10, imagem com licença válida 5, categoria 5 |
| Atualidade dos valores | 10 | máximo até 7 dias da última conferência; zero em 30 dias |

Sem comissão informada não há nota. Os pesos e as referências são critérios fixos definidos no projeto, **não** dados de mercado, e a nota não prevê vendas. Para mudar, edite as constantes no início de `apps/api/app/modules/products/scoring.py`.

O botão **Conferi, nada mudou** renova a data de conferência sem alterar valores.

## Histórico

Cada cadastro, alteração, exclusão e restauração grava o valor anterior e o novo, na mesma transação da mudança. A aplicação não tem permissão no banco para editar ou apagar o histórico.
