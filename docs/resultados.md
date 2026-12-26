# Resultados

Menu **Resultados**: visualizações, cliques, vendas e comissões que **você** registrou ou importou. O sistema não consulta redes nem lojas, não estima números e não conta cliques.

## Registro

Um registro traz os números de **um dia**, lidos em **uma origem** (TikTok, Instagram, Shopee, Mercado Livre ou outra).

- **Use o número do dia, não o acumulado.** Os totais somam os registros. Se você anotar "1.000 no total" hoje e "1.200 no total" amanhã, o sistema somará 2.200.
- **Em branco é diferente de zero.** Em branco aparece como "Sem dado". Zero quer dizer que você conferiu e não houve nenhum.
- **Produto e vídeo são opcionais.** Sem eles, o número entra nos totais como "não identificado".
- **Venda ou comissão ligada a um produto ou vídeo exige evidência:** número do pedido, nome do relatório ou código do link. O banco também recusa sem ela. O sistema guarda o que você escreveu, mas não confere se é verdade. Não escreva dados do comprador.
- Escolher um vídeo preenche o produto dele, que já está no cadastro. Nenhum outro vínculo é deduzido.

## Duplicidade

Dois registros são o mesmo quando têm iguais **data, origem, produto, vídeo e evidência**. Maiúsculas, acentos e espaços repetidos não contam.

| Situação | No formulário | No CSV |
|---|---|---|
| Mesmo registro | Recusa | "Repetida" ou, com outros números, "Em conflito". Não grava |
| Mesmos números no dia, com outra evidência | Pede confirmação | Avisa e grava, se você confirmar |

O sistema **não** percebe a mesma venda anotada em duas origens diferentes, por exemplo em "Shopee" e em "Outra".

## Cálculos

- **Totais:** soma dos registros do filtro que informam o número.
- **Taxa de cliques** (cliques ÷ visualizações), **vendas por clique** e **comissão por venda:** usam só registros que trazem os dois números juntos. A tela diz quantos foram. Visualizações de um registro não são divididas por cliques de outro.
- **Gráficos:** por dia até 31 dias, por semana até 26 semanas, por mês até 3 anos e depois por ano. Dia sem registro fica vazio.
- Registros de produtos ou vídeos excluídos continuam nos totais.

## Filtros

Período, produto, vídeo, loja do produto e origem dos números. **Loja** é a plataforma do cadastro do produto, então registros sem produto ficam de fora. **Origem** é onde o número foi lido. O resumo, a lista e a exportação usam o mesmo filtro.

## Importar CSV

1. Baixe o modelo em **Importar CSV**.
2. Envie o arquivo e confira a prévia. **Nada é gravado nesse passo.**
3. Confirme. Se alguma linha ficar de fora, é preciso marcar que você está ciente.

A gravação é tudo ou nada. Se o arquivo ou os dados mudarem entre a prévia e a confirmação, nada é gravado e uma nova prévia é pedida. **Desfazer** exclui os registros de uma importação, e cada um pode ser restaurado.

| Coluna | Formato |
|---|---|
| `data` (obrigatória) | `25/12/2026` ou `2026-12-25` |
| `origem` (obrigatória) | TikTok, Instagram, Shopee, Mercado Livre ou Outra |
| `produto`, `video` | Nome igual ao do cadastro |
| `codigo_produto`, `codigo_video` | Código do CSV exportado. Tem preferência sobre o nome |
| `visualizacoes`, `cliques`, `vendas` | Número inteiro: `1500` ou `1.500` |
| `comissao` | `1234,56`, `1.234,56` ou `1234.56`. `1.234` é recusado, por ter duas leituras |
| `evidencia` | Texto de até 300 caracteres |

Limites: 1 MB e 5.000 linhas. Aceita ponto e vírgula, vírgula ou tabulação, em UTF-8 ou no padrão do Excel. Relatórios baixados direto das lojas têm outras colunas e precisam ser passados para o modelo.

## Exportar

**Exportar CSV** baixa os registros do filtro atual, no mesmo formato da importação, e abre no Excel em português. Textos que uma planilha executaria como fórmula recebem um apóstrofo na frente; a importação o retira.
