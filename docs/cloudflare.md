# Página de ofertas na Cloudflare

A página pública vai para a internet e o painel continua só no seu computador. **Nada foi publicado**: o arquivo foi testado no emulador da Cloudflare, sem conta real.

## Como funciona

O painel monta um ZIP com a página pronta: a lista, uma página por produto e as imagens. Você envia esse arquivo à Cloudflare. Seu login, suas notas, comissões e vídeos não entram nele.

| Item | O que saber |
|---|---|
| Custo | R$ 0. [Visitas a arquivos prontos são gratuitas e sem limite](https://developers.cloudflare.com/pages/functions/pricing), e a Cloudflare [diz não pedir cartão](https://developers.cloudflare.com/plans/) para começar |
| Endereço | `NOME.pages.dev`, se o nome estiver livre. O do DuckDNS não serve aqui |
| Atualização | Manual: baixe e envie de novo a cada mudança |
| Computador | Pode ficar desligado |
| Uso comercial | Não encontrei proibição, mas não consegui ler os [termos](https://www.cloudflare.com/terms/) por inteiro. Leia antes de publicar, principalmente a parte de restrições de uso (2.2) |

## 1. Preparar a página

Em **Página pública**, no painel:

1. Adicione os produtos. Em cada um, escolha link e imagem e marque **Visível na página**.
2. Confira em **Ver prévia**.
3. Em **Página na internet**, clique em **Baixar página**. "Publicar página" só vale para o endereço local e não é necessário.

Para conferir o arquivo antes, extraia o ZIP e abra o `index.html`.

## 2. Publicar pela primeira vez

Os nomes dos botões podem mudar.

1. Crie a conta em <https://dash.cloudflare.com/sign-up>, confirme o e-mail e ative a verificação em duas etapas.
2. Abra **Workers & Pages > Create application > Get started > Drag and drop your files**. Se houver escolha entre Workers e Pages, use **Pages**.
3. Digite o nome do projeto, que vira o endereço, e arraste o ZIP, sem extrair.
4. Clique em **Deploy site**. **A partir daqui a página é pública.**
5. Abra o endereço no celular e teste o botão de cada produto.

Se pedir cartão ou mostrar um preço, pare: não é o caminho gratuito.

## 3. Atualizar

1. No painel, clique em **Baixar página** de novo.
2. Na Cloudflare, abra o projeto, clique em **Create a new deployment**, escolha **Production** e envie o ZIP novo.

Envie sempre que mudar um produto, link, texto ou imagem. Se um link parar de funcionar, ele continua na internet até o próximo envio.

| O que muda sozinho | Quando |
|---|---|
| O preço some e dá lugar a "Veja o preço no anúncio" | 7 dias depois de conferido |
| A imagem some da página | Quando a licença dela vence. O arquivo só sai da Cloudflare no próximo envio |

Para manter os preços, clique em "Conferi, nada mudou" no produto e envie de novo, uma vez por semana.

## 4. Tirar do ar

Na Cloudflare, abra o projeto e use **Settings > Delete project**. Os dados do seu computador não mudam.

## Limites

- Até 1.000 arquivos por envio; com o máximo de 100 produtos, a página usa cerca de 300.
- O sistema não conta visitas nem cliques. Use os números do painel de afiliado da loja.
- Os buscadores continuam bloqueados, como na página local. Divulgue o endereço no perfil das redes.
- Produto com link recusado pela loja ou anúncio encerrado não é detectado.

## Plano de volta

Não há migração. Para voltar, suba o sistema pela pasta da versão anterior.
