# Produção de vídeos

## Modo de produção com mídia local

Em **Vídeos > Criar vídeo**, escolha o produto, um conteúdo salvo e o modelo. O sistema monta as cenas com:

- o gancho, as falas do roteiro e o CTA do conteúdo, sem escrever frases novas;
- as imagens e os vídeos associados ao produto, com licença válida, na ordem de envio.

Nada é baixado da internet, e nenhum campo aceita endereço de mídia. Tudo pode ser ajustado no editor: ordem, mídia, textos, durações, corte e enquadramento. Mudar o conteúdo depois não muda o vídeo.

## Modelos

Todos são verticais, 9:16, com textos longe das áreas que os aplicativos cobrem.

| Modelo | Uso |
|---|---|
| Tela cheia | A mídia ocupa tudo; texto no alto e legenda embaixo |
| Vitrine | Mídia em cartão sobre fundo claro |
| Painel | Mídia em cima e textos em painel colorido |

## Limites

| Item | Limite |
|---|---|
| Cenas | 1 a 30, de 1 a 30 segundos cada |
| Duração total | 3 minutos |
| Texto na tela | 120 caracteres por cena |
| Legenda | 400 caracteres por cena, dividida em telas de até três linhas |

- Emojis não são desenhados.
- Um clipe mais curto que a cena para no último quadro.
- Vídeos HDR podem sair com cores alteradas.

## Áudio

- **Narração:** um áudio enviado por você. O sistema **não gera narração por IA**, porque não há provedor configurado. Se a narração for mais longa que as cenas, a geração é bloqueada; "Ajustar cenas à narração" corrige as durações.
- **Legendas:** são o texto que você escreve em cada cena, com tempo proporcional ao tamanho. Não são sincronizadas palavra por palavra com a voz.
- **Trilha:** só com licença comprovada, veja [conteudo-e-midia.md](conteudo-e-midia.md). Repete até o fim e abaixa durante a narração.
- **Som dos clipes:** desligado por padrão. Ao ligar, confira se o clipe não tem música de terceiros.

Créditos exigidos pela licença aparecem na tarefa, para você copiar na publicação.

## Prévia e MP4

| | Prévia | MP4 final |
|---|---|---|
| Tamanho | 540 × 960 | 1080 × 1920 |
| Uso | conferir rápido | publicar |

Os dois usam H.264, AAC e 30 quadros por segundo. Também é possível baixar as legendas em SRT.

Antes de liberar o arquivo, o sistema o decodifica inteiro e confere imagem, som, duração e resolução, e grava o SHA-256.

## Tarefas e falhas

**Vídeos > Tarefas e falhas** lista cada tentativa, com andamento, motivo da falha e detalhes técnicos. O registro nunca é apagado. Tarefas em andamento podem ser canceladas. Se o computador desligar no meio, a tarefa aparece como falha cerca de 4 minutos depois de religar; basta gerar de novo.

Fica guardada só a prévia mais recente de cada vídeo. Os MP4 finais ficam até você usar "Apagar arquivo", mesmo com o vídeo excluído.

## O que bloqueia a geração

- mídia excluída, danificada ou com licença vencida, conferida ao pedir e de novo ao gerar;
- trilha sem comprovante;
- textos com alertas não confirmados, nas mesmas regras da fábrica de conteúdo. Desligar o aviso "Publicidade" também pede confirmação.
