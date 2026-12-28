# Produtos e links de afiliados

Tudo é digitado, colado ou enviado por você. O sistema não abre as URLs, não busca preço, comissão ou imagem e não gera links. Em **Criar anúncio**, ele lê o que está escrito no próprio link: veja [anuncio-pelo-link.md](anuncio-pelo-link.md).

## Produto

| Campo | Regra |
|---|---|
| Nome | 2 a 200 caracteres |
| Plataforma | Shopee ou Mercado Livre; não muda depois do cadastro |
| URL do produto | Formato da plataforma escolhida. O mesmo anúncio não pode ser cadastrado duas vezes |
| Preço | Opcional, maior que zero, até 2 casas decimais. Vazio aparece como "Não informado"; depois de informado, não volta a ficar vazio. A importação continua pedindo |
| Comissão | Opcional, de 0 a 100%. Vazia significa "não informada" e nunca é preenchida pelo sistema |
| Características | Opcionais, até 20. Copie só o que está no anúncio; relato de uso e depoimento são recusados. São os únicos atributos usados nos textos gerados |
| Descrição, vendedor, avaliação (0 a 5), endereço da imagem | Opcionais, só para consulta. O que falta aparece como "Pendente de preenchimento". A imagem não é baixada: para usar, cadastre em **Mídia** com a licença |
| Categoria, observações | Opcionais. As observações são internas e nunca entram nos textos |

Excluir é sempre reversível: o produto sai das listas e pode ser restaurado pelo filtro **Situação: Excluídos**. Uma categoria em uso não pode ser excluída.

## Importar

Em **Produtos → Importar**:

1. Cole endereços, um por linha, ou envie um CSV feito no modelo da própria tela. O limite é de 1.000 por vez.
2. O sistema reconhece a plataforma e o código do anúncio só pelo texto do endereço, **sem abrir a página**, e mostra uma prévia: novos, repetidos e com erro, com o motivo.
3. Ao confirmar, os novos entram em uma fila. Cada um mostra o que está pendente.
4. Com nome e preço preenchidos, o item vira produto. **Cadastrar prontos** faz isso com até 200 de uma vez.

Um link curto de afiliado (`s.shopee.com.br`, `meli.la`) não revela o produto. Você escolhe o produto já cadastrado ou informa a página dele. Nenhum link é gravado sem você confirmar que o gerou no programa oficial.

| Coluna do CSV | Observação |
|---|---|
| `url_original`, `url_afiliado` | Pelo menos uma |
| `plataforma` | Opcional; se vier, precisa combinar com o endereço |
| `nome`, `descricao`, `preco`, `imagem`, `vendedor`, `avaliacao`, `comissao` | Vazio fica pendente. `1.234` é recusado por ter duas leituras: escreva `1234,00` |
| `categoria` | Precisa existir em **Categorias**; senão fica pendente |
| `verificado_em` | Dia em que você conferiu os dados. Vazio usa a data da importação |

Se o anúncio já está cadastrado, a importação não altera os dados dele: só acrescenta o link de afiliado, se houver um novo. **Desfazer** descarta o que ainda está na fila; o que já virou produto continua. Nada é apagado do banco.

Cada dado guarda a origem (digitado ou CSV) e a data, visíveis em **Origem de cada dado** na página do produto. Produtos anteriores a esta função aparecem sem esse registro até a próxima alteração.

## Gerar links de afiliado

Em **Links → Gerar links**, ou pelo botão na página do produto. O sistema organiza a tarefa; quem gera o link é você, no programa oficial.

1. Marque os produtos sem link e clique em **Separar para converter** (até 100 por plataforma).
2. **Copie os endereços** e abra o portal oficial pelo botão.
3. Gere os links lá e cole todos de volta, um por linha.
4. Confira os pares, confirme que os links são seus e grave.

Como o sistema sugere o par:

| Situação | O que acontece |
|---|---|
| A linha traz também a página do produto, como em uma planilha | O produto é reconhecido pelo código do anúncio |
| Só links curtos, na mesma quantidade de produtos separados | Vale a ordem da lista, com aviso para você conferir |
| Quantidade diferente, ou algum link recusado no meio | O sistema não adivinha: você escolhe |

Links repetidos, de outra plataforma ou já cadastrados são recusados com o motivo. A gravação é de todos os pares ou de nenhum. O histórico guarda o endereço original e o link convertido, mesmo que o produto ou o link mude depois.

O sistema não entra na sua conta, não guarda senha e não abre os links. A geração automática está desligada nas duas plataformas; o motivo aparece na própria tela.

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
