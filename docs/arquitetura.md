# Arquitetura

```
navegador ──> web (Next.js :3000) ──/api──> api (FastAPI :8000) ──> PostgreSQL
                                               │                        ▲
                                               ├──> Redis ──> worker (Celery + FFmpeg)
                                               │                        │
                                               ├── volume video_files <─┘
                                               └──> voz (Piper :8001), também usada pelo worker
                publicador ──> PostgreSQL (fila) ──┐
                                               └──> saida (:8002) ──> só Meta e TikTok
```

O navegador usa só a origem do Next.js, que repassa `/api`. Por isso não há CORS, e o cookie fica na mesma origem.

## Autenticação

- **Administrador único.** Criado apenas por linha de comando; não há cadastro pela web. Uma restrição única no banco impede o segundo registro, mesmo com chamadas simultâneas.
- **Senha** com Argon2id, de 12 a 128 caracteres.
- **Sessão no servidor.** O cookie leva um token aleatório de 256 bits (`HttpOnly`, `SameSite=Strict`); o banco guarda só o SHA-256. Sair ou trocar a senha invalida a sessão na hora. Expira em 60 minutos sem uso ou 12 horas no total.
- **CSRF.** Todo método que altera estado exige `Origin` conhecida, o que vale também para chamadas por `curl`.
- **Força bruta.** 5 tentativas por e-mail e 20 por IP a cada 15 minutos, contadas no Redis antes de verificar a senha. Sem Redis, o login é recusado (503).
- **Respostas** iguais para senha errada e e-mail inexistente; erros de validação não devolvem o que foi digitado.
- **IP do visitante.** Em produção a API aceita `X-Forwarded-For` só da rede que divide com o Nginx, e o Nginx substitui o valor recebido. Em desenvolvimento a API vê o IP do container `web`, então o limite por IP é compartilhado.

## Produção

- `docker-compose.prod.yml` usa a mesma imagem da API e uma imagem compilada do frontend. O Nginx recebe tudo e envia `/api` direto à API.
- Oito redes. Duas têm saída para a internet: `public`, só com o Nginx (e o certbot, quando roda), e `internet`, só com a porta de saída.
- Containers com disco somente leitura, sem privilégios do Linux e com limite de memória e processos.
- `app/core/http.py` conta os bytes de cada envio e só aceita arquivos grandes com sessão válida.
- `apps/web/src/proxy.ts` cria a política de conteúdo, com um nonce por página. Por isso todas as telas são montadas a cada acesso.
- Use `@/modules/shell/link` no lugar de `next/link`: ele evita pré-carregar telas à toa.

## Isolamento de dados

| Camada | Como |
|---|---|
| Papéis do banco | `affiliate_app` (API e worker) só lê e grava linhas; `affiliate_owner` (migrações) altera a estrutura. A API não recebe a senha do dono |
| Exclusão e histórico | O papel `affiliate_app` não tem permissão de `DELETE` em produtos, links, mídias, comprovantes, conteúdos, vídeos, tarefas de vídeo, rascunhos de publicação, resultados, importações e categorias, nem de `UPDATE` ou `DELETE` no histórico, nas versões de conteúdo e nos comprovantes de licença |
| Rede | PostgreSQL e Redis não abrem portas no computador; o container `web` não os alcança |
| Portas | Painel e API atendem só em `127.0.0.1` |
| Testes | Containers, rede sem acesso externo e banco em memória próprios; a suíte se recusa a rodar fora de um banco `_test` |
| Redis | Bancos separados: 0 aplicação, 1 fila, 2 resultados |
| Sessões | Encerrar uma sessão não afeta as demais |

Não há separação por cliente ou usuário (multi-tenant), porque o sistema tem um administrador só.

## Produção de vídeos

1. A API confere as licenças, grava uma tarefa com uma cópia das cenas e a envia à fila.
2. O worker confere as licenças de novo, renderiza em pasta temporária, verifica o arquivo e só então o move para o volume `video_files`.
3. A cada segundo o worker grava o andamento. Se a tarefa foi cancelada, ele encerra o FFmpeg.
4. Uma rotina por minuto marca como falha a tarefa sem sinal há 3 minutos e reenvia a que ficou esquecida na fila.

O FFmpeg 7.0.2 vem do pacote Python `imageio-ffmpeg`, com versão fixa no `uv.lock`. O formato de cada arquivo é imposto pela assinatura e só arquivos locais podem ser abertos, então um arquivo disfarçado não faz o FFmpeg acessar outro endereço. `app/modules/video/renderer.py` não conhece banco nem fila.

`app/modules/studio` escreve o roteiro por estilo, só com dados do cadastro, e escolhe cenas pelo tempo. `app/modules/voice` é o adaptador de narração: um provedor novo implementa `VoiceProvider` e entra em `registry.py`. O serviço `apps/voz` é separado por causa da licença GPL e não tem saída para a internet; `VOICE_URL` vazio desliga a voz.

## Conexões com redes

- `app/modules/connections` tem um adaptador por rede (`meta.py`, `tiktok.py`), com o contrato em `base.py`. `client.py` é o único ponto que chama as plataformas, e passa pela porta de saída (`app/gateway.py`).
- `vault.py` cifra cada acesso e o prende à sua linha e coluna. O banco recusa valor sem cifra.
- A volta do login chega de outro site, sem a sessão. A tentativa aberta e um cookie próprio, `SameSite=Lax`, provam a origem; a resposta é uma página que recarrega o painel, já com a sessão.
- Renovação e verificação travam a linha: duas ao mesmo tempo não gastam o mesmo acesso.
- Detalhes em [etapa-9d-conexoes.md](etapa-9d-conexoes.md).

## Publicação por API

- `app/modules/publishing` separa quem pede de quem envia. `service.py` (API) grava o pedido confirmado; `engine.py` roda só no serviço `publicador` (`app/publisher.py`) e o executa.
- A fila é a tabela `publications`, não o Redis: uma mensagem entregue duas vezes seria uma publicação repetida. Cada passo é gravado antes do seguinte, com mudança condicionada à situação anterior.
- Depois do passo que publica, nada é reenviado. Sem resposta, a situação é `uncertain`: só há consultas, até a rede ou o administrador decidir.
- Dois índices únicos parciais impedem repetir o mesmo rascunho ou o mesmo vídeo em uma conta.
- `instagram.py` e `tiktok.py` seguem o contrato de `base.py`. No TikTok, o fim do envio já conclui; no Instagram, há um passo separado para publicar, e tudo é conferido de novo antes dele.
- `publication_events` guarda cada passo e só aceita inclusão.
- `app/modules/overview` conta os números do painel, separados por origem.
- Detalhes em [etapa-9f-publicacao.md](etapa-9f-publicacao.md).

## Publicações e página pública

- `app/modules/posts` não tem cliente de rede social nem agendador. A saída é um ZIP, montado só com rascunhos aprovados. A API confere tudo de novo ao exportar: licenças, link igual ao aprovado e SHA-256 do MP4.
- `app/modules/landing` tem dois routers. O de administração exige login. O público, em `/api/v1/public/landing`, devolve apenas os campos de `PublicItem`: comissão, observações e identificadores internos não saem.
- Nenhuma rota pública redireciona. O endereço do afiliado aparece como link comum, com `rel="sponsored nofollow"`.
- As páginas públicas do Next.js leem a API com `publicGet`, que não repassa a sessão.

## Resultados

- `app/modules/imports` lê os endereços como texto e nunca os abre. O leitor de CSV comum fica em `app/core/csv_table.py`.
- `app/modules/conversions` orienta a geração de links no portal oficial e pareia o que o usuário traz de volta. Não tem cliente HTTP. Os textos e endereços oficiais ficam em `assistants.py`.
- `app/modules/analytics` só guarda o que o usuário informa; não tem cliente HTTP. Nulo quer dizer "não informado" e nunca vira zero.
- Duas regras também estão no banco: venda ou comissão com produto exige evidência, e um índice único impede registros repetidos entre os ativos.
- A prévia da importação não grava. Ela devolve um `digest` do arquivo e do resultado mostrado; a confirmação refaz a leitura e responde 409 se o `digest` for outro. A gravação ocorre em uma só transação.

## Criar um módulo novo

1. API: crie `app/modules/<nome>/` e registre o router em `app/main.py`. Use `CurrentAdmin` ou `dependencies=[Depends(require_admin)]`; um teste falha se uma rota nova ficar sem login. Rotas públicas entram na lista de exceções desse teste.
2. Se houver tabelas, importe os modelos em `app/core/models.py` e gere a migração:

   ```powershell
   docker compose run --rm migrate alembic revision --autogenerate --rev-id 0007 -m "descricao"
   ```

   Revise o arquivo gerado e aplique com `docker compose run --rm migrate alembic upgrade head`.
3. Tarefas em segundo plano: inclua o módulo em `include`, em `app/worker/celery_app.py`.
4. Web: crie `src/modules/<nome>/` e chame `requireAdmin()` no início de cada página protegida.
