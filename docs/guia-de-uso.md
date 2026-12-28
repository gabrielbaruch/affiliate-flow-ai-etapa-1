# Guia de uso

Do produto à publicação, na ordem. Para instalar, veja [instalacao-windows.md](instalacao-windows.md).

## Anúncio pelo link

1. Em **Produtos > Criar anúncio**, cole o link e clique em **Analisar produto**. Fotos, observação e link de afiliado são opcionais.
2. Confira a análise. **Confirmado** veio do link ou de você; **Sugerido** é ideia para o tipo de produto.
3. Escolha **Gerar vídeo** (roteiros de 90, 60, 45, 30 e 15 s) ou **Gerar descrição**.
4. Revise, copie, ou faça a montagem com as suas fotos e exporte o MP4.

Detalhes e limites em [anuncio-pelo-link.md](anuncio-pelo-link.md).

## Já tenho o vídeo

1. Em **Publicar vídeo**, envie o arquivo (MP4, MOV ou WebM, até 300 MB).
2. Escolha o produto, clique em **Gerar descrição** e ajuste o texto.
3. Clique em **Preparar publicação**, revise e aprove cada rascunho.

Detalhes, situações e limpeza automática em [publicar-video-pronto.md](publicar-video-pronto.md).

## Caminho completo

| Passo | Onde | O que fazer |
|---|---|---|
| 1. Produto | **Produtos > Importar** | Cole os endereços dos anúncios ou envie um CSV. Complete nome e preço. O sistema não abre a página nem inventa dados |
| 2. Link | **Links > Gerar links de afiliado** | Copie o endereço, gere o link no portal oficial da loja e cole aqui |
| 3. Mídia | **Mídia** | Envie fotos e clipes seus, dizendo a origem e a licença |
| 4. Vídeo | **Vídeos > Abrir estúdio** | Escolha estilo, voz e duração. Assista, ajuste e gere a versão final |
| 5. Rascunho | **Publicações** | Prepare a publicação, revise a legenda e aprove |
| 6. Publicação | **Central** | Publique pela API ou baixe o pacote e publique à mão |
| 7. Página | **Página pública** | Escolha as ofertas, baixe a página e [envie à Cloudflare](cloudflare.md) |
| 8. Resultados | **Resultados** | Registre cliques, vendas e comissões, à mão ou por CSV |

O **Painel** resume tudo e diz de onde vem cada número.

## Proteja o login

Em **Segurança**, ative a verificação em duas etapas. Além da senha, o painel passa a pedir um código do seu celular.

1. Instale um aplicativo gratuito, como Google Authenticator ou Microsoft Authenticator.
2. Em **Segurança**, digite a senha, leia o QR Code e confirme com o código que aparecer.
3. Guarde os 10 códigos de recuperação longe do celular. Eles aparecem uma única vez.

## O que o sistema nunca faz sozinho

- Publicar algo que você não confirmou.
- Reenviar uma publicação quando a rede não respondeu.
- Apagar vídeos, a menos que você ligue a [limpeza automática](publicar-video-pronto.md#limpeza-automática).
- Gerar link de afiliado, preencher comissão, inventar característica ou depoimento.
- Entrar nas suas contas: o login é feito no site de cada rede, e a senha não passa por aqui.

## Rotina recomendada

| Quando | O que fazer |
|---|---|
| Toda semana, e antes de atualizar | [Cópia de segurança](instalacao-windows.md#cópia-de-segurança). Guarde outra fora do computador |
| Todo mês | Abra **Conexões** e veja se algum acesso está perto de vencer |
| Depois de cada publicação | Abra o perfil e confira |
| Depois de restaurar uma cópia | Confira o perfil, ligue a publicação de novo e refaça os agendamentos |

Guarde também o arquivo `.env`, em lugar separado da cópia. Sem ele, será preciso conectar as redes de novo e entrar com um código de recuperação.

## Quando algo der errado

| O que aparece | O que fazer |
|---|---|
| "O publicador está parado" | Rode `docker compose up -d --wait` na pasta do projeto |
| "Resultado incerto" | Olhe o perfil e responda na tela o que você vê |
| "Perdeu o horário" | O computador estava desligado. Prepare um novo envio |
| "O acesso da conta não vale mais" | Conecte de novo em **Conexões** |
| "Envio parado" em Publicar vídeo | Escolha o mesmo arquivo de novo: ele continua de onde parou |
| Vídeo parado na fila | Veja **Serviços**; o worker precisa estar no ar |
| "Código inválido ou já usado" | Espere o próximo código. Se continuar, acerte a hora do celular e do computador e reinicie o computador |
| Perdi o celular | Entre com um código de recuperação. Em **Segurança**, desligue a verificação e ative de novo no aparelho novo |
| Perdi o celular e os códigos | `docker compose exec api python -m app.cli disable-2fa` |
| Esqueci a senha do painel | `docker compose exec api python -m app.cli reset-password` |

Mais problemas comuns no [guia de instalação](instalacao-windows.md#problemas-comuns).

**Nunca envie a ninguém, nem em conversas de suporte:** o arquivo `.env`, a senha das cópias, o QR Code, os códigos de recuperação ou as chaves dos aplicativos da Meta e da TikTok.
