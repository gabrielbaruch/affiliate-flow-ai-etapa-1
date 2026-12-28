# Correções e velocidade (fases 1 e 2 da auditoria)

Feitas em 27/12/2026. Custo: R$ 0. **Não mudam o banco de dados** e não incluem pacotes novos.

## O que mudou

| Antes | Agora |
|---|---|
| Clicar antes de a tela terminar de carregar apagava o formulário | O botão só liga quando a tela está pronta |
| Endereço com acento, sem `https://`, do site para celular ou copiado com texto junto era recusado | É limpo e aceito. Link curto do aplicativo é recusado com a explicação do que fazer |
| Rascunho de vídeo do estúdio nascia sem legenda | Nasce com legenda e hashtags feitas só com o cadastro, com o aviso de publicidade |
| Foto acima de 5 MB ou de iPhone (HEIC) era recusada | Até 50 MB, com redução automática |
| O estúdio não avisava que o vídeo sairia menor que o pedido | Mostra a duração prevista antes, e avisa depois |
| Vídeo sem nenhuma foto era montado sem aviso | Pede confirmação |
| Duas abas abertas: a última apagava a alteração da outra | A segunda é avisada e nada se perde |
| Rascunho repetido e produto parecido passavam em silêncio | Rascunho repetido pede confirmação; produto parecido é apontado |

## Medições

No ambiente de teste, com 4 núcleos e dados fictícios. **O Windows não foi medido.**

| Medida | Antes | Agora |
|---|---|---|
| MP4 final de 30 s, mesmo vídeo | 40,6 s | 21,1 s |
| Abrir telas pelo menu | não comparado aqui | 21 a 70 ms |
| Sinal de que o clique foi recebido, com rede lenta | nenhum | 5 ms |
| Situação dos serviços | cerca de 1 s | 8 a 31 ms |
| Miniaturas ao voltar à tela | baixadas de novo | não são baixadas de novo |

O MP4 ficou 10% maior no vídeo medido (de 3,9 para 4,3 MB), com imagem equivalente. A previsão de duração errou até 12% com voz e 4% sem voz, em 54 vídeos de cada tipo.

O MP4 usa até 3 cenas ao mesmo tempo, com cerca de 0,6 GB de memória cada. Se o computador ficar sem memória, acrescente `RENDER_PARALLEL=1` ao `.env` e suba de novo. No servidor o padrão já é 1.

## Plano de volta

Não há migração: a versão anterior abre os mesmos dados. Isso foi testado nos dois sentidos. Na pasta da versão anterior:

```powershell
docker compose up -d --build --wait
```
