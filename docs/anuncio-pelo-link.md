# Anúncio pelo link

Fluxo: colar o link, analisar, gerar, revisar e exportar. O cadastro completo continua em **Preencher o cadastro completo à mão**.

## O que sai do link

O sistema lê só o texto do endereço. Ele não abre a página da loja, não faz login e não segue link curto.

| Dado | De onde vem | Como aparece |
|---|---|---|
| Loja e código | Endereço do anúncio | Confirmado |
| Nome | Endereço, quando a loja o escreve nele | "Lido no link" |
| Características | Termos do nome (como Bluetooth ou 500ml) e lista que você colar | "Lido no link" ou informado |
| Categoria | Tipo reconhecido pelo nome | "Sugerido pelo sistema" |
| Preço e comissão | Nunca preenchidos | "Não informado" |

O Mercado Livre tira os acentos do endereço. O sistema repõe os mais comuns; confira o nome.

Links curtos e de afiliado não dizem qual é o produto. Se o link já estiver em um produto, ele é aberto; se não, só o nome é pedido.

Link repetido abre o produto existente. Características, descrição ou observação entram apenas se estavam vazias; nada é trocado.

## Análise e textos

As sugestões vêm de regras escritas em `apps/api/app/modules/ads/knowledge.py`, não de uma IA. São gerais para o tipo de produto e não foram conferidas no anúncio. Todo texto passa pela verificação de alegações antes de ser gravado.

Descrição e roteiros ficam em **Conteúdos**. Gerar outra vez cria uma versão; as anteriores, editadas ou não, continuam no histórico.

## Vídeo

**Gerar vídeo** escreve o roteiro com a direção de cada cena. O vídeo hiper-realista não é gerado: nenhum gerador está conectado. **Fazer montagem** usa as suas fotos e clipes, com voz e legendas, e é identificada como montagem.

## Banco e plano de volta

A migração `0013` só torna o preço opcional. Nenhum dado é alterado e nenhuma coluna é removida.

Antes de atualizar, faça uma cópia de segurança. Para voltar à versão anterior:

1. Informe o preço dos produtos que estão sem ele, inclusive os excluídos. Sem isso a volta para e diz quantos faltam.
2. Com a versão nova ainda instalada, rode:

```powershell
docker compose run --rm migrate alembic downgrade 0012
```

3. Instale a versão anterior.

Ou restaure a cópia feita antes da atualização, junto com a versão anterior.
