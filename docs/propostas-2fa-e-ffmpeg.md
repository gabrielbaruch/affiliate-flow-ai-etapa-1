# Propostas: 2FA e FFmpeg

> **As duas foram aprovadas e feitas em 26/12/2026.** Como ficou: [etapa-9h-2fa-e-ffmpeg.md](etapa-9h-2fa-e-ffmpeg.md). Este texto é a proposta original.

# 1. Autenticação em dois fatores (TOTP)

Além da senha, o login pede um código de 6 dígitos de um aplicativo autenticador (Google Authenticator, Microsoft Authenticator, Aegis e outros). É gratuito e funciona sem internet.

## Como vai funcionar

**Ativação**, no painel, em uma tela nova "Segurança":

1. Você confirma a senha atual.
2. O painel mostra um QR Code e a chave em texto. O QR é gerado no próprio sistema.
3. Você digita um código. Só depois de um código certo o 2FA fica ativo.
4. Aparecem 10 códigos de recuperação, **uma única vez**.
5. As outras sessões são encerradas.

A ativação é opcional no início. Quem não ativar entra como hoje.

**Login:** a senha certa não abre a sessão. Ela cria um desafio de 5 minutos, e só o código correto abre a sessão. Senha errada continua com a mesma resposta de hoje.

**Regras do código:** 30 segundos, tolerância de um intervalo para cada lado, cada código vale uma vez, no máximo 5 erros por desafio, além do limite por IP.

## Recuperação

| Situação | O que fazer |
|---|---|
| Sem o celular, com código de recuperação | Entrar com ele. Cada um vale uma vez |
| Poucos códigos restantes | Gerar outros 10 no painel, com senha e código; os antigos deixam de valer |
| Sem celular e sem códigos | No computador ou na VPS: `docker compose exec api python -m app.cli disable-2fa`. Pede confirmação, encerra as sessões e registra no histórico |
| Senha esquecida | `reset-password`, como hoje. **Não** desliga o 2FA |
| Banco restaurado de um backup | Volta o 2FA da data do backup; se não servir, usar `disable-2fa` |

Quem controla o computador consegue desligar o 2FA. Isso é intencional: ele protege contra roubo de senha, não contra acesso à máquina.

## O que fica guardado

- Chave do autenticador **cifrada** no banco. A chave que a cifra fica no `.env` (`TOTP_ENCRYPTION_KEY`), então um backup do banco vazado não basta para gerar códigos.
- Códigos de recuperação só como hash.
- **Sem a `TOTP_ENCRYPTION_KEY`, o 2FA salvo não abre.** Guarde o `.env` com o backup, mas em outro lugar.

## Dependências

| Pacote | Uso |
|---|---|
| `pyotp` | Cálculo do código |
| `segno` | QR Code em SVG |
| `cryptography` | Cifra da chave |

Todos gratuitos. As versões serão conferidas com `pip-audit` na implementação.

## Arquivos afetados

| Arquivo | Mudança |
|---|---|
| `apps/api/pyproject.toml`, `uv.lock` | 3 pacotes |
| `apps/api/alembic/versions/0012_*.py` | Colunas do 2FA em `admin_users` e tabela `admin_recovery_codes`. Só acrescenta; não altera dados |
| `apps/api/app/core/config.py` | `TOTP_ENCRYPTION_KEY` |
| `apps/api/app/modules/auth/` | `models`, `schemas`, `service`, `router`, `rate_limit` e novo `totp.py` |
| `apps/api/app/cli.py` | `disable-2fa` |
| `apps/api/app/modules/history/` | Eventos de ativação e desativação |
| `apps/web/src/modules/auth/login-form.tsx` | Segunda etapa |
| `apps/web/src/app/seguranca/`, menu | Tela nova |
| `docker-compose.yml`, `docker-compose.prod.yml`, `docker-compose.test.yml` | Nova variável, só para a API |
| `.env.example`, `.env.production.example` | Nova variável |
| `scripts/setup.ps1`, `scripts/vps/gerar-env.sh` | Criar a chave **e acrescentá-la a um `.env` existente sem trocar as senhas** |
| `apps/api/tests/`, `docs/` | Testes e guia |

## Impactos

- **Relógio:** o código depende da hora. O WSL pode atrasar depois de suspender o computador, e aí códigos certos seriam recusados. O roteiro do Windows mede isso.
- **Instalação existente:** é preciso rodar o `setup.ps1` atualizado antes de subir. Sem a chave, o sistema funciona, mas a ativação fica indisponível.
- **Volta atrás:** desligar o 2FA e voltar à versão anterior, com backup feito antes.

## Testes de aprovação

1. Sem 2FA ativo, o login atual não muda.
2. Ativação exige senha e código corretos.
3. Só a senha não abre nenhuma rota protegida.
4. Código certo entra; errado, vencido ou repetido não.
5. Tolerância de um intervalo, e não de dois.
6. Bloqueio após 5 erros; desafio expira em 5 minutos.
7. Duas tentativas simultâneas com o mesmo código: só uma entra.
8. Código de recuperação vale uma vez; novos invalidam antigos.
9. Chave e códigos nunca aparecem no banco em texto, nos logs ou nas respostas.
10. `disable-2fa` e `reset-password` pela linha de comando.
11. Sessões antigas encerradas ao ativar.
12. Backup, restauração e troca da chave de cifra.
13. Migração sobre dados da versão atual, sem perda.
14. Fluxo no navegador, celular e teclado, e a suíte atual inteira.

# 2. FFmpeg

## Situação

| | Atual | Recomendada |
|---|---|---|
| Pacote | `imageio-ffmpeg` 0.6.0, de janeiro de 2025 | `imageio-ffmpeg` 0.8.2, de novembro de 2026 |
| FFmpeg | 7.0.2, de 2024 | 9.0.2 com 17 correções posteriores, de 30/09/2026 |
| Manutenção | A série 7.0 não aparece entre as [versões atuais](https://www.ffmpeg.org/download.html), que são 9.1, 9.0.3, 8.1.4, 8.0.4 e 7.1.6, entre outras | Série 9.0, ativa |

Na Etapa 7 recomendei trocar pelo FFmpeg do Debian. **Esta opção é melhor:** muda uma linha, mantém o mesmo pacote e pôde ser testada.

Ela não é a última versão (9.0.3, de 28/11/2026). Usar a mais nova exigiria baixar o programa por outro meio e cuidar das atualizações à mão.

Não consegui abrir a página de segurança do FFmpeg, então **não posso listar quais falhas afetam a 7.0.2**. Registros públicos citam falhas de 2026 que incluem a série 7.0, como a [CVE-2026-125201](https://everycve.com/CVE-2026-125201), em um recurso que o sistema não usa (Vulkan).

## O que já foi ensaiado, em cópia separada

| Teste | Resultado |
|---|---|
| Renderização, mídia, vídeo e segurança | 104 testes passaram |
| Modelos `fullscreen`, `card` e `panel`, antes e depois | Mesmos 371 quadros; semelhança (SSIM) de 0,999 em 1 |
| Tempo | Igual, de 17 a 24 s por vídeo |
| Tamanho do MP4 | Diferença menor que 0,3% |
| Tamanho da imagem Docker | Cerca de 130 MB maior |

## Riscos

- **Compatibilidade:** avisos ou formatos raros podem mudar de comportamento. Vídeos já prontos não são afetados.
- **Pacote mais novo:** desde a 0.8.0 o programa vem de outra origem de compilação. O `uv.lock` fixa o arquivo exato por hash.
- **Windows:** nenhuma diferença, pois roda dentro do container. Falta medir no seu computador.
- **Volta atrás:** desfazer a linha e reconstruir. Não mexe no banco.

## Plano de regressão

1. Alterar `pyproject.toml` e `uv.lock`, só esse pacote.
2. Suíte completa, não só os 104 testes.
3. Os três modelos com foto, clipe, legenda, narração e trilha, comparados quadro a quadro com a versão atual.
4. Envio de MP4, MOV, WebM, MP3, WAV e M4A, inclusive vídeo de celular real.
5. Arquivos disfarçados, corrompidos e enormes continuam recusados.
6. Cancelamento, tempo esgotado e disco cheio.
7. Conferir o vídeo no TikTok e no Instagram **por você, em rascunho**, sem publicar.
8. `pip-audit` e Trivy na imagem nova.
