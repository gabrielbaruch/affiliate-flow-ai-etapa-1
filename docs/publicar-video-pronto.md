# Publicar vídeo pronto

Para quem já tem o vídeo: enviar, escolher o produto, gerar a descrição, revisar e publicar. O vídeo não precisa ser criado no sistema.

## Passo a passo

1. Em **Publicar vídeo**, escolha o arquivo, confirme que ele é seu ou autorizado e clique em **Enviar vídeo**.
2. Escolha o produto. Dá para fazer isso depois: o vídeo fica em "Aguardando produto".
3. Clique em **Gerar descrição** e ajuste o texto.
4. Marque Instagram, TikTok ou os dois e clique em **Preparar publicação**. Isso cria um rascunho por rede; nada é publicado.
5. Revise e aprove cada rascunho. Depois, publique pela Central ou baixe o pacote.

## Arquivos aceitos

| Regra | Valor |
|---|---|
| Formatos | MP4, MOV e WebM |
| Tamanho | Até 300 MB |
| Duração | De 3 segundos a 15 minutos. O TikTok aceita até 10 minutos |

O arquivo chega em partes de 8 MB. Se a conexão cair, o envio tenta de novo sozinho. Se a página fechar, escolha o mesmo arquivo e ele continua de onde parou.

Um vídeo que as redes já aceitam só troca de embalagem, sem perder qualidade. Os demais, como os de iPhone em HEVC ou HDR, viram MP4 em até 1080p. A localização e o modelo do aparelho gravados no arquivo não passam para o MP4 publicado.

O arquivo enviado fica guardado ao lado do convertido até a limpeza ou até você excluir o vídeo. Cada vídeo ocupa cerca de duas vezes o seu tamanho, também na cópia de segurança.

Arquivo cortado, danificado ou de outro formato é recusado com o motivo.

## Descrição

O sistema **não assiste ao vídeo**. Ele escreve com o cadastro do produto e com o que você contar em **O que aparece no vídeo?**. O texto traz abertura, informações, benefícios, chamada, hashtags e o aviso de publicidade. Os benefícios são sugestões: confira antes de aprovar.

Há um encaixe para um leitor de vídeo por IA em `apps/api/app/modules/uploads/watching.py`, desligado. Ligá-lo depende de um serviço e da sua autorização.

O link de afiliado não vai na legenda, porque lá ele não é clicável. Use-o no seu perfil; ele também está no pacote.

## Situações

| Aparece | Significa |
|---|---|
| Enviando arquivo, Envio parado | O arquivo ainda não chegou inteiro |
| Conferindo e preparando | Conferência e, se preciso, conversão |
| Aguardando produto, Pronto | Falta escolher o produto; pronto para usar |
| Rascunho, Em revisão, Aprovado | Espera a sua decisão |
| Agendada | Só no Instagram |
| Enviando, A rede está processando | O arquivo está indo ou a rede está trabalhando nele |
| Rascunho no aplicativo | Falta terminar no TikTok |
| Publicada | Confirmada pela rede ou informada por você |
| Resultado incerto | A resposta se perdeu. O sistema consulta a rede e não reenvia |
| Falhou | Mostra o motivo e permite tentar de novo |

O mesmo vídeo não sai duas vezes na mesma conta. Se você enviar o mesmo arquivo de novo, a tela avisa.

## Limpeza automática

Fica em **Publicar vídeo > Limpeza automática** e começa **desligada**. Ligada, apaga o vídeo 7 dias depois da publicação. Vale também para os vídeos do estúdio.

Só apaga quando tudo isto é verdade:

- todas as redes escolhidas para o vídeo foram publicadas e confirmadas;
- não há publicação agendada, em andamento, com falha, incerta ou como rascunho no TikTok;
- passaram 7 dias da última confirmação e 24 horas desde que você ligou a limpeza;
- você não marcou **Manter**.

| Apaga | Nunca apaga |
|---|---|
| O MP4 final | Descrição, roteiro, legenda e hashtags |
| O arquivo que você enviou | Histórico e endereço da publicação |
| As prévias dessa versão | Produto, fotos e clipes da biblioteca |

O arquivo apagado não volta. Se o vídeo só existe no sistema, baixe uma cópia antes. As cópias de segurança antigas continuam com ele.

## Banco e plano de volta

A migração `0014` só acrescenta: a tabela `uploaded_videos`, a origem do vídeo, as marcas de limpeza e a chave da limpeza. Os registros existentes não mudam.

Antes de atualizar, faça uma cópia de segurança. Sem nenhum vídeo enviado, a volta é direta. Com a versão nova ainda instalada, rode:

```powershell
docker compose run --rm migrate alembic downgrade 0013
```

Depois instale a versão anterior. Com vídeos enviados, a volta para e diz quantos são, porque a versão anterior não sabe mostrá-los. Nesse caso, restaure a cópia feita antes da atualização, junto com a versão anterior.

## O que ainda não foi comprovado

Os testes usam redes simuladas. O envio a contas reais do Instagram e do TikTok depende de conectar as contas e da sua autorização.
