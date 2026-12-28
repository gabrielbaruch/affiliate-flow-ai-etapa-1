# Publicações e página pública

## Rascunhos para TikTok e Instagram

Em **Publicações > Preparar publicação**, escolha o produto. O sistema cria um rascunho para cada rede com o MP4 final, a legenda e as hashtags e o link de afiliado. A legenda pode vir de um conteúdo salvo ou já pronta, escrita só com os dados do cadastro. Repetir o mesmo vídeo na mesma rede pede confirmação. Cada rascunho é independente.

Esta tela só prepara e aprova: **nada é enviado às redes por aqui.** Depois de aprovar, publique à mão com o pacote ou pela [Central](etapa-9f-publicacao.md), que nasce desligada e pede a sua confirmação.

### Aprovação

| Situação | O que pode acontecer |
|---|---|
| Rascunho | Editar e enviar para revisão |
| Em revisão | Aprovar, ou pedir ajustes com uma observação |
| Precisa de ajustes | Editar e enviar de novo |
| Aprovado | Baixar o pacote ou reabrir |

- Só segue para revisão o que tem MP4 final, link, legenda e nenhum alerta pendente.
- Salvar qualquer mudança derruba a aprovação.
- Depois de aprovado, o pacote é bloqueado se o link mudar, uma licença vencer ou o vídeo for apagado ou alterado.
- O histórico guarda cada mudança de situação. Como há um só administrador, quem aprova é a mesma pessoa que escreve.

### Pacote

O ZIP tem uma pasta por rede e por rascunho:

| Arquivo | Conteúdo |
|---|---|
| `video.mp4` | O vídeo aprovado, sem alteração |
| `legenda.txt` | Legenda e hashtags, para colar |
| `link-de-afiliado.txt` | O link do produto |
| `legendas.srt` | Legendas do vídeo, se houver |
| `leia-me.txt` | Passo a passo, créditos exigidos e avisos |

Na lista de publicações, dá para marcar até 10 aprovados e baixar um pacote só.

### Limites das redes

Legenda e hashtags somam no máximo 2.200 caracteres. A partir de 6 hashtags aparece um aviso, que não bloqueia. As redes mudam esses números sem avisar e as fontes públicas divergem, então **confira no aplicativo**. Para ajustar, edite `apps/api/app/modules/posts/networks.py`.

## Página pública

Endereço: <http://localhost:3000/ofertas>. Abre sem login quando está publicada; fora do ar, responde "não disponível".

Em **Página pública**, no painel:

1. Adicione produtos. Eles entram ocultos.
2. Escolha link, imagem, descrição e se o preço aparece. Marque "Visível na página".
3. Use "Ver prévia" e depois "Publicar página". A partir daí, as mudanças valem na hora.

### Links

- O aviso de publicidade aparece em todas as telas e não pode ser retirado.
- A lista leva à página do produto, dentro do site. Ela mostra o endereço da loja por extenso, e só o botão "link de afiliado" abre a loja, em outra aba.
- Não há redirecionamento automático, contagem regressiva nem janela que abre sozinha.
- O sistema não conta cliques nem coleta dados de visitantes.

### O que sai da página sozinho

- produto excluído, ou com o link excluído;
- imagem excluída ou com licença vencida (o produto continua, sem imagem);
- preço conferido há mais de 7 dias. "Conferi, nada mudou", na página do produto, o traz de volta.

### Colocar na internet

No computador a página só abre nele mesmo, porque as portas atendem apenas `localhost`. Para divulgar as ofertas, baixe a página e envie à Cloudflare, como em [cloudflare.md](cloudflare.md), ou instale o sistema inteiro em um servidor, como em [producao.md](producao.md). Os buscadores continuam bloqueados, inclusive em produção.
