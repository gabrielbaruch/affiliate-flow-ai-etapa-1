# Etapa 9F: central de publicação, agenda e painel

**Situação: pronta e testada com redes simuladas. Nunca publicou em uma conta real.** Tudo nasce desligado.

## Como funciona

1. Você aprova o rascunho em **Publicações**, como antes.
2. Em **Central**, liga "Permitir publicação por API" na rede desejada. Isso não envia nada.
3. Clica em **Publicar**, confere conta, vídeo, legenda e link, marca a autorização e envia.
4. A tela mostra cada passo até a rede confirmar.

O pacote ZIP continua disponível em "Prefiro publicar à mão". Depois de publicar, registre ali, para o sistema não oferecer o mesmo rascunho de novo.

| | Instagram | TikTok |
|---|---|---|
| O que acontece | O Reel é publicado com a legenda | O vídeo chega à caixa de entrada do aplicativo, **sem a legenda**; você cola, marca conteúdo comercial e publica |
| Agendamento | Sim, depois da validação | Não |
| Publicação direta | Sim | Pronta, mas desligada: só com aprovação da TikTok, que é improvável para este uso |
| Limites conferidos | 3 segundos a 15 minutos, 300 MB e a cota diária da conta | 3 segundos a 10 minutos |

O link de afiliado não vai junto: use o perfil da rede ou a página de ofertas.

## Validação da conta

Depois da primeira publicação confirmada pela rede, abra o perfil e veja se ela aparece, também para outra pessoa. Só então use **"Vi na rede e está certo"**. Isso valida a conta e libera a opção de agendar.

## Agendamento

- Vale para o Instagram, de 5 minutos a 30 dias à frente, no horário de Brasília. Cada publicação pede a sua autorização.
- **O computador, o Docker e o sistema precisam estar ligados na hora.** Passados 15 minutos, nada é publicado com atraso: a situação vira "Perdeu o horário" e você decide.
- Pouco antes de enviar, tudo é conferido de novo. Se o rascunho, o link, o vídeo ou a conta mudou, o envio para.
- Desligar a chave na Central cancela na hora o que estava esperando.

## Situações

| Situação | O que fazer |
|---|---|
| Na fila, Agendada, Enviando | Dá para cancelar |
| A rede está processando | Esperar. No Instagram, ainda dá para cancelar |
| Rascunho no aplicativo | Concluir no TikTok. Se a tela não perceber sozinha, use "Está publicada" |
| **Resultado incerto** | A resposta da rede se perdeu. **O sistema não reenvia.** Ele consulta a rede por até 26 horas; olhe o perfil e diga o que vê |
| Falhou, Perdeu o horário | Ler o motivo e preparar um novo envio |

## Proteção contra repetição

- Um rascunho só pode ter um envio ativo ou concluído por conta. O mesmo vídeo também não vai duas vezes para a mesma conta, nem por outro rascunho. Quem garante é o banco.
- Clicar duas vezes conta como um pedido só.
- Se o sistema cair no meio, o pedido vira "Falhou" quando nada podia ter sido publicado, e "Resultado incerto" quando podia.
- **Limite:** se você restaurar uma cópia de segurança antiga, o sistema esquece o que foi publicado depois dela. Por isso a restauração desliga a publicação e cancela os agendamentos. Confira o perfil antes de ligar de novo.
- O mesmo conteúdo gerado de novo como outro MP4 é outro vídeo para o sistema.

## Painel

Os números aparecem separados em **contado pelo sistema**, **confirmado pela plataforma** e **informado por você**. Não há estimativas. Visualizações, cliques e vendas não são lidos das redes.

## Como fazer o primeiro teste real

1. Siga [etapa-9d-conexoes.md](etapa-9d-conexoes.md) para criar o aplicativo e conectar a conta.
2. Escolha um vídeo que possa ficar no ar ou ser apagado depois. Não há publicação "de mentira" no Instagram.
3. Publique pela Central e confira o perfil.

## Fontes e o que falta confirmar

Pesquisa de dezembro de 2026, pelo que a busca mostrou das páginas oficiais, que não abriram daqui.

| Ponto | Fonte |
|---|---|
| Envio do arquivo, situação e publicação do Reel | [Meta](https://developers.facebook.com/documentation/instagram-platform/content-publishing) |
| Cota de publicações. As páginas dizem 50 e 100; o sistema pergunta à conta | [Meta](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/content_publishing_limit) |
| Formato, duração e tamanho do Reel | [Meta](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media) |
| Rascunho na caixa de entrada | [TikTok](https://developers.tiktok.com/docs/en/content-posting-api-reference-upload-video) |
| Envio em partes | [TikTok](https://developers.tiktok.com/docs/en/content-posting-api-media-transfer-guide) |
| Situação do envio | [TikTok](https://developers.tiktok.com/docs/en/content-posting-api-reference-get-video-status) |
| Publicação direta e opções da conta | [TikTok](https://developers.tiktok.com/docs/en/content-posting-api-reference-direct-post) |
| O que a tela precisa mostrar | [TikTok](https://developers.tiktok.com/docs/en/content-sharing-guidelines) |

**[confirmar no primeiro teste real]**

- Se o acesso de Página guardado na 9D serve para publicar.
- Se o envio de arquivo funciona com o aplicativo em modo de desenvolvimento, e se o Reel fica visível para todos.
- Se a Meta exige o "Login do Facebook para Empresas" para o envio de arquivo, como uma página dela indica.
- Se o rascunho do TikTok funciona no Sandbox.
- A duração máxima do rascunho no TikTok: usamos 10 minutos, valor que não conferi em fonte oficial.

## Banco: migração 0011

Acrescenta `publications`, `publication_events` e `integration_settings`, e a coluna `validated_at` em `social_connections`. Nada existente é alterado.

## Plano de volta

A volta apaga os pedidos e os seus registros no histórico; **o que já foi publicado continua na rede**. Cancele antes o que estiver agendado e faça uma cópia de segurança. Na pasta da 9F, um comando por vez:

```powershell
docker compose stop web api worker
```

```powershell
docker compose rm -sf publicador
```

```powershell
docker compose run --rm migrate alembic downgrade 0010
```

Depois, na pasta da 9D:

```powershell
docker compose up -d --build --wait
```
