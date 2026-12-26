# Etapa 9D: conexões oficiais com Instagram e TikTok

**Situação: pronta e testada com redes simuladas. Nunca foi usada com uma conta real.** O painel mostra "Não validado" até isso acontecer. Conectar não publica nada: isso é feito na [Central](etapa-9f-publicacao.md), com a sua confirmação.

## O que o sistema faz

- Login no site oficial da rede (OAuth). A sua senha nunca passa por aqui.
- Mostra conta, validade e permissões que faltam.
- "Verificar agora" pergunta à rede se o acesso ainda vale. Na TikTok, renova sozinho quando precisa; no Instagram, é preciso conectar de novo antes do prazo mostrado.
- "Desconectar" pede a revogação à rede e apaga o acesso daqui, mesmo se ela não responder. Nesse caso, o painel avisa para remover o aplicativo também na sua conta.

## O que você precisa fazer

As telas das redes mudam. Se um nome estiver diferente, procure o equivalente; na dúvida, pare e pergunte.

### Instagram

1. A conta do Instagram precisa ser **profissional** e estar ligada a uma **Página do Facebook** sua.
2. Em <https://developers.facebook.com>, crie um aplicativo para a API do Instagram com **login do Facebook**. Mantenha em **modo de desenvolvimento**.
3. No login do Facebook, em URIs de redirecionamento OAuth válidos, cadastre:
   `http://localhost:3000/api/v1/connections/instagram/callback`
4. Copie o ID e a chave secreta do aplicativo. Se a Meta usar "Login do Facebook para Empresas", copie também o ID da configuração, criada com as permissões que o painel lista.

### TikTok

1. Em <https://developers.tiktok.com>, crie um aplicativo e, dentro dele, um **Sandbox**.
2. Adicione Login Kit (plataforma **Desktop**) e Content Posting API, com `user.info.basic` e `video.upload`.
3. Cadastre o retorno: `http://localhost:3000/api/v1/connections/tiktok/callback`
4. Inclua a sua conta entre as contas de teste do Sandbox.
5. Copie a client key e o client secret **do Sandbox**.

### Guardar as chaves

**Nunca mande essas chaves em mensagem, print ou GitHub.** Na pasta do sistema:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\configurar-redes.ps1
```

```powershell
docker compose up -d --wait
```

Depois abra **Conexões** no painel e use "Conectar". Se mudou a porta do painel, use o endereço de retorno que a própria tela mostra.

## Segurança

| Risco | Proteção |
|---|---|
| Vazamento do banco ou da cópia de segurança | Acessos cifrados (AES-256-GCM). A chave, `CONNECTIONS_KEY`, fica só no `.env` |
| Alguém forjar a volta do login | Código de uso único, válido por 10 minutos e só no navegador que começou; PKCE na TikTok |
| Segredos em registros | O log guarda o caminho sem os códigos; respostas das redes não são registradas |
| Acesso a outros endereços | A API fala com as redes por um serviço próprio, `saida`, que só aceita `graph.facebook.com`, `rupload.facebook.com` e endereços de `tiktokapis.com`. Ele não vê o conteúdo. No computador, a rede do Docker ainda permitiria outra saída à API; na produção, não |
| Permissão demais | Pede só o necessário. `business_management` entra apenas se você marcar a opção do portfólio |

A sessão do painel não mudou. A volta do login é a única rota nova sem sessão.

**Se perder o `.env`,** os acessos guardados não abrem mais: desconecte e conecte de novo. Ele não entra na cópia de segurança.

## Fontes e o que falta confirmar

Pesquisa de dezembro de 2026. As páginas oficiais não abriram daqui; os pontos vieram do que a busca mostrou delas.

| Ponto | Fonte |
|---|---|
| Login da Meta e troca do código | [Meta](https://developers.facebook.com/documentation/facebook-login/guides/advanced/manual-flow) |
| Acesso longo e acesso de Página | [Meta](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived) |
| Conferência do acesso | [Meta](https://developers.facebook.com/docs/graph-api/reference/debug_token) |
| Revogação | [Meta](https://developers.facebook.com/documentation/facebook-login/guides/permissions/request-revoke) |
| Permissões para publicar | [Meta](https://developers.facebook.com/documentation/instagram-platform/content-publishing) |
| Login da TikTok, PKCE em hexadecimal e `localhost` com porta | [TikTok](https://developers.tiktok.com/docs/en/login-kit-desktop) |
| Renovação e revogação | [TikTok](https://developers.tiktok.com/docs/en/oauth-user-access-token-management) |
| Sandbox com até 10 contas | [TikTok](https://developers.tiktok.com/blog/introducing-sandbox) |

**[confirmar no primeiro teste real]**

- Se a Meta aceita `http://localhost`: só fontes de terceiros dizem que sim, em modo de desenvolvimento.
- Se a sua Página exige a permissão do portfólio empresarial. Desenvolvedores relatam que sim, quando ela pertence a um.
- Se `video.upload` funciona no Sandbox sem revisão.
- Com que tipo de acesso a publicação funciona: as páginas da Meta divergem entre acesso de Página e de pessoa. Hoje guardamos o de Página.

## Banco: migração 0010

Acrescenta `social_connections` e `oauth_attempts`. Nada existente é alterado, e a aplicação não pode apagar linhas delas.

## Plano de volta

A volta apaga as contas conectadas e os seus registros no histórico. **Desconecte as contas no painel antes**: apagar o banco não revoga o acesso na rede. Faça uma cópia de segurança. Na pasta da 9D, um comando por vez:

```powershell
docker compose stop web api worker
```

```powershell
docker compose rm -sf saida
```

```powershell
docker compose run --rm migrate alembic downgrade 0009
```

Depois, na pasta da 9E:

```powershell
docker compose up -d --build --wait
```
