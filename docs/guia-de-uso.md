# Guia de uso

Do produto à publicação, na ordem. Para instalar, veja [instalacao-windows.md](instalacao-windows.md).

## Caminho completo

| Passo | Onde | O que fazer |
|---|---|---|
| 1. Produto | **Produtos > Importar** | Cole os endereços dos anúncios ou envie um CSV. Complete nome e preço. O sistema não abre a página nem inventa dados |
| 2. Link | **Links > Gerar links de afiliado** | Copie o endereço, gere o link no portal oficial da loja e cole aqui |
| 3. Mídia | **Mídia** | Envie fotos e clipes seus, dizendo a origem e a licença |
| 4. Vídeo | **Vídeos > Abrir estúdio** | Escolha estilo, voz e duração. Assista, ajuste e gere a versão final |
| 5. Rascunho | **Publicações** | Prepare a publicação, revise a legenda e aprove |
| 6. Publicação | **Central** | Publique pela API ou baixe o pacote e publique à mão |
| 7. Resultados | **Resultados** | Registre cliques, vendas e comissões, à mão ou por CSV |

O **Painel** resume tudo e diz de onde vem cada número.

## O que o sistema nunca faz sozinho

- Publicar algo que você não confirmou.
- Reenviar uma publicação quando a rede não respondeu.
- Gerar link de afiliado, preencher comissão, inventar característica ou depoimento.
- Entrar nas suas contas: o login é feito no site de cada rede, e a senha não passa por aqui.

## Rotina recomendada

| Quando | O que fazer |
|---|---|
| Toda semana, e antes de atualizar | [Cópia de segurança](instalacao-windows.md#cópia-de-segurança). Guarde outra fora do computador |
| Todo mês | Abra **Conexões** e veja se algum acesso está perto de vencer |
| Depois de cada publicação | Abra o perfil e confira |
| Depois de restaurar uma cópia | Confira o perfil, ligue a publicação de novo e refaça os agendamentos |

Guarde também o arquivo `.env`, em lugar separado da cópia. Sem ele, será preciso conectar as redes de novo.

## Quando algo der errado

| O que aparece | O que fazer |
|---|---|
| "O publicador está parado" | Rode `docker compose up -d --wait` na pasta do projeto |
| "Resultado incerto" | Olhe o perfil e responda na tela o que você vê |
| "Perdeu o horário" | O computador estava desligado. Prepare um novo envio |
| "O acesso da conta não vale mais" | Conecte de novo em **Conexões** |
| Vídeo parado na fila | Veja **Serviços**; o worker precisa estar no ar |
| Esqueci a senha do painel | `docker compose exec api python -m app.cli reset-password` |

Mais problemas comuns no [guia de instalação](instalacao-windows.md#problemas-comuns).

**Nunca envie a ninguém, nem em conversas de suporte:** o arquivo `.env`, a senha das cópias ou as chaves dos aplicativos da Meta e da TikTok.
