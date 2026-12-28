# AFFILIATE FLOW AI

Etapa 9H: produtos e links de afiliados (Shopee e Mercado Livre), fábrica de conteúdo com roteiros por modelos locais e versões, biblioteca de mídia com origem e licença, estúdio de vídeos verticais com voz local, legendas sincronizadas e FFmpeg, rascunhos para TikTok e Instagram com aprovação e exportação, conexão oficial com Instagram e TikTok e central de publicação com agenda (desligadas por padrão, ainda não validadas com conta real), página pública de ofertas, e resultados com registro manual, gráficos e CSV. O login aceita verificação em duas etapas. Roda localmente, sem API paga: só acessa as redes que você conectar, não faz scraping, não gera links e só publica o que você confirmar, um envio por vez. Os arquivos para instalar em uma VPS estão prontos e testados localmente, mas nada foi implantado.

- **Como usar, do produto à publicação: [docs/guia-de-uso.md](docs/guia-de-uso.md)**
- **Instalação no Windows: [docs/instalacao-windows.md](docs/instalacao-windows.md)**
- **Instalação em VPS Linux: [docs/producao.md](docs/producao.md)**
- **Painel na internet, com o sistema no computador: [docs/ponte.md](docs/ponte.md)**
- **Página de ofertas na internet, com o painel no computador: [docs/cloudflare.md](docs/cloudflare.md)**
- **Servidor gratuito da Oracle, passo a passo: [docs/oracle.md](docs/oracle.md)**
- **Segurança, testes e riscos: [docs/etapa-9g-seguranca-e-testes.md](docs/etapa-9g-seguranca-e-testes.md)**
- **Verificação em duas etapas e FFmpeg 9: [docs/etapa-9h-2fa-e-ffmpeg.md](docs/etapa-9h-2fa-e-ffmpeg.md)**
- Auditoria da Etapa 7 e custos de hospedagem: [docs/auditoria-seguranca.md](docs/auditoria-seguranca.md)

## Início rápido (PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

```powershell
docker compose up -d --build --wait
```

```powershell
docker compose exec api python -m app.cli create-admin
```

Abra <http://localhost:3000>. A documentação interativa da API fica em <http://localhost:8000/docs>.

## Estrutura

```
apps/
  api/                 FastAPI + Celery (mesma imagem, processos separados)
    app/core/          configuração, banco, Redis, proteções HTTP
    app/modules/       um diretório por módulo: auth, products, affiliate_links,
                       content, media, video, studio, voice, connections, publishing, overview, posts, landing, analytics,
                       categories, history, platforms, health, system
    app/worker/        Celery e tarefas
    alembic/           migrações
    tests/
  voz/                 narração local (Piper, GPL-3.0-or-later)
  web/                 Next.js
    src/app/           rotas
    src/modules/       um diretório por módulo
infra/postgres/init/   criação dos papéis do banco
infra/nginx/           configuração do Nginx de produção
scripts/               instalação, cópia de segurança, redes e verificação no Windows
scripts/vps/           instalação, certificado, backup, restauração e atualização
docs/                  instalação, auditoria e arquitetura
docker-compose.yml       uso no computador
docker-compose.dev.yml   acréscimo para quem altera o código
docker-compose.test.yml  testes, em pilha separada
docker-compose.prod.yml  produção
```

- [docs/anuncio-pelo-link.md](docs/anuncio-pelo-link.md): do link ao anúncio, limites e plano de volta
- [docs/publicar-video-pronto.md](docs/publicar-video-pronto.md): enviar vídeo pronto, descrição, limpeza automática e plano de volta
- [docs/produtos-e-links.md](docs/produtos-e-links.md): regras de cadastro, formatos de URL e pontuação
- [docs/etapa-9b-importacao-e-backup.md](docs/etapa-9b-importacao-e-backup.md): importação, cópia de segurança e plano de volta
- [docs/etapa-9c-assistentes-de-links.md](docs/etapa-9c-assistentes-de-links.md): assistentes da Shopee e do Mercado Livre e plano de volta
- [docs/conteudo-e-midia.md](docs/conteudo-e-midia.md): geração de textos, versões, mídia e como trocar o provedor
- [docs/videos.md](docs/videos.md): montagem, áudio, trilhas, exportação e falhas
- [docs/etapa-9e-estudio-de-video.md](docs/etapa-9e-estudio-de-video.md): estúdio, vozes e estilos
- [docs/publicacoes-e-pagina.md](docs/publicacoes-e-pagina.md): rascunhos, aprovação, pacote para publicar e página pública
- [docs/etapa-9d-conexoes.md](docs/etapa-9d-conexoes.md): criar os aplicativos e conectar Instagram e TikTok
- [docs/etapa-9f-publicacao.md](docs/etapa-9f-publicacao.md): Central, agendamento, situações e Painel
- [docs/correcoes-e-velocidade.md](docs/correcoes-e-velocidade.md): correções e ganhos de velocidade, com medições e plano de volta
- [docs/resultados.md](docs/resultados.md): registro de números, cálculos, importação e exportação de CSV
- [docs/arquitetura.md](docs/arquitetura.md): segurança e como criar um módulo novo

## Testes

Rodam em containers, rede e banco próprios; não tocam nos seus dados.

```powershell
docker compose -f docker-compose.test.yml run --rm --build api-tests
```

```powershell
docker compose -f docker-compose.test.yml down
```

Com o sistema no ar, confira os serviços:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
```

Frontend (exige Node.js 24, em `apps/web`): `npm ci`, `npm test`, `npm run lint`, `npm run typecheck`, `npm run build`.

## Health checks

| Endereço | Verifica | Login |
|---|---|---|
| `GET :8000/api/v1/health/live` | processo da API | não |
| `GET :8000/api/v1/health/ready` | banco, migrações e Redis (503 se algo falhar) | não |
| `GET :8000/api/v1/system/status` | os anteriores e o worker | sim |
| `GET :3000/healthz` | processo do frontend | não |
