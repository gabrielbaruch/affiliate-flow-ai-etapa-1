# Instalação em uma VPS Linux

Nada aqui foi executado em servidor real. O procedimento foi ensaiado em containers, com domínio fictício e um servidor de certificados local. Leia antes o [relatório de auditoria](auditoria-seguranca.md), que lista riscos e custos.

**Quer o servidor gratuito da Oracle?** Siga [oracle.md](oracle.md).

**Atalho:** com o domínio já apontando para o servidor, o instalador faz os passos 1, 2 e 4 a 7. Ele pode ser rodado de novo se algo falhar:

```bash
git clone https://github.com/gabrielbaruch/affiliate-flow-ai-etapa-1.git /opt/affiliate-flow && cd /opt/affiliate-flow && scripts/vps/instalar.sh
```

Os passos abaixo são para quem prefere fazer à mão. O instalador não cria o usuário `operador` nem desliga a entrada do `root` por chave.

```
internet ──443──> nginx ──/api/──> api ──> postgres
           80 (só redireciona)      │  └──> redis ──> worker
                    └──/──> web ────┘
```

Só o Nginx abre portas. Os demais serviços ficam em redes sem saída para a internet, menos `saida`, que só alcança os endereços da Meta e da TikTok.

## O que é preciso ter

- **VPS** com Ubuntu 24.04 LTS, processador x86 ou ARM, 2 vCPU, 4 GB de memória e 60 GB de disco, com acesso `root` por chave SSH.
- **Domínio**, ou subdomínio, que você possa apontar para a VPS.
- **Um lugar fora da VPS** para a cópia dos backups.

Troque `ofertas.seudominio.com.br` e `IP_DA_VPS` pelos seus valores nos comandos abaixo.

## 1. Proteger o servidor

Entre como `root`, atualize o sistema e instale o básico:

```bash
apt update && apt -y full-upgrade && apt -y install ca-certificates curl git gnupg ufw unattended-upgrades
```

Crie o usuário que vai administrar o servidor e copie para ele a sua chave SSH:

```bash
adduser --gecos "" operador && usermod -aG sudo operador && rsync --archive --chown=operador:operador ~/.ssh /home/operador
```

**Abra outro terminal** e confirme que `ssh operador@IP_DA_VPS` funciona. Só então desligue a entrada por senha e a do `root`:

```bash
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/00-seguranca.conf && sudo sshd -t && sudo systemctl restart ssh
```

Firewall, com SSH, HTTP e HTTPS:

```bash
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw --force enable
```

O Docker abre portas sem passar pelo `ufw`. Por isso, não acrescente `ports:` a outros serviços do Compose. Se o provedor oferecer firewall próprio, libere nele apenas 22, 80 e 443.

Correções automáticas de segurança do Ubuntu e 2 GB de memória de troca, úteis na construção das imagens:

```bash
sudo dpkg-reconfigure -f noninteractive unattended-upgrades
```

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 2. Instalar o Docker

Pelo repositório oficial, conforme a [documentação do Docker](https://docs.docker.com/engine/install/ubuntu/):

```bash
sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
```

```bash
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list
```

```bash
sudo apt update && sudo apt -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Não coloque o `operador` no grupo `docker`: isso equivale a dar acesso de `root` sem senha. Os comandos seguintes usam `sudo`.

## 3. Apontar o domínio

No painel do domínio, crie um registro **A** de `ofertas.seudominio.com.br` para o IP da VPS. **Não crie registro AAAA (IPv6)**: do modo como o Docker trata IPv6 por padrão, todos os visitantes apareceriam com o mesmo endereço, e o limite de tentativas de login seria compartilhado.

Confira, até aparecer o IP da VPS:

```bash
getent ahostsv4 ofertas.seudominio.com.br
```

## 4. Baixar e configurar

```bash
sudo git clone https://github.com/gabrielbaruch/affiliate-flow-ai-etapa-1.git /opt/affiliate-flow
```

```bash
cd /opt/affiliate-flow && sudo scripts/vps/gerar-env.sh ofertas.seudominio.com.br
```

O arquivo `.env.production` recebe senhas aleatórias e só o `root` o lê. **Guarde uma cópia dele em um gerenciador de senhas.** Sem a `BACKUP_PASSPHRASE`, nenhum backup abre. Para vê-lo:

```bash
sudo cat /opt/affiliate-flow/.env.production
```

## 5. Subir

O Nginx precisa de um certificado para iniciar, então o primeiro é provisório:

```bash
sudo scripts/vps/certificado.sh provisorio
```

```bash
sudo scripts/vps/compose.sh build --pull && sudo scripts/vps/compose.sh up -d --wait
```

Crie o administrador. A senha é pedida na tela, com 12 caracteres ou mais; use uma longa e exclusiva:

```bash
sudo scripts/vps/compose.sh exec api python -m app.cli create-admin
```

## 6. HTTPS

O [Let's Encrypt](https://letsencrypt.org/) é gratuito. Ao emitir, você aceita os termos dele e informa um e-mail. O domínio já deve apontar para a VPS, com a porta 80 aberta. Ensaie primeiro, pois há limite de tentativas reais:

```bash
sudo scripts/vps/compose.sh run --rm certbot certonly --webroot -w /var/www/acme -d ofertas.seudominio.com.br --email voce@seudominio.com.br --agree-tos --no-eff-email --non-interactive --dry-run
```

Se terminar com "The dry run was successful", emita:

```bash
sudo scripts/vps/certificado.sh emitir voce@seudominio.com.br
```

O script confere se o certificado e a chave combinam, instala e recarrega o Nginx sem derrubar o site. A renovação roda duas vezes por dia e só age quando está na hora. Mantenha essa frequência: a validade dos certificados cairá para 64 dias em fevereiro de 2027 e 45 dias em fevereiro de 2028 ([Let's Encrypt](https://letsencrypt.org/2025/12/02/from-90-to-45)).

O que fica ativo: TLS 1.2 e 1.3, redirecionamento de HTTP para HTTPS e HSTS de um ano. Por causa do HSTS, os navegadores se recusarão a abrir este domínio sem HTTPS.

## 7. Agendar backup, renovação e verificação

```bash
sudo tee /etc/cron.d/affiliate-flow > /dev/null <<'FIM'
17 3 * * *    root /opt/affiliate-flow/scripts/vps/backup.sh >> /var/log/affiliate-flow.log 2>&1
41 5,17 * * * root /opt/affiliate-flow/scripts/vps/certificado.sh renovar >> /var/log/affiliate-flow.log 2>&1
7 8 * * *     root /opt/affiliate-flow/scripts/vps/verificar.sh >> /var/log/affiliate-flow.log 2>&1
FIM
```

```bash
printf '/var/log/affiliate-flow.log {\n  monthly\n  rotate 6\n  compress\n  missingok\n  create 600 root root\n}\n' | sudo tee /etc/logrotate.d/affiliate-flow
```

Faça o primeiro backup e confira tudo:

```bash
sudo scripts/vps/backup.sh && sudo scripts/vps/verificar.sh
```

O resultado esperado é uma lista de `[OK]` e "Tudo certo.".

## Backup

`backup.sh` junta o banco (com fotos, clipes e comprovantes, que ficam nele) e os vídeos gerados em um arquivo cifrado com AES-256, em `/var/backups/affiliate-flow`. Ele relê o arquivo antes de dar o backup por feito e mantém os 14 mais recentes (`BACKUP_KEEP`). O site continua no ar.

**Um backup que só existe na VPS se perde com ela.** Do seu computador, copie os arquivos toda semana, ou use outro armazenamento seu. Eles saem da VPS já cifrados. Na VPS, prepare a cópia mais recente:

```bash
sudo sh -c 'install -o operador -m 600 "$(ls /var/backups/affiliate-flow/*.gpg | tail -n 1)" /home/operador/ultimo-backup.tar.gpg'
```

No seu computador:

```bash
scp operador@IP_DA_VPS:ultimo-backup.tar.gpg .
```

Uma vez por mês, confira se um backup abre. Nada é alterado:

```bash
sudo scripts/vps/restaurar.sh /var/backups/affiliate-flow/ARQUIVO.tar.gpg --conferir
```

## Restauração

```bash
sudo scripts/vps/restaurar.sh /var/backups/affiliate-flow/ARQUIVO.tar.gpg
```

Também aceita a cópia `.copia` feita no Windows pelo `backup.ps1`; nesse caso, ele pede a senha dela.

O script confere o arquivo, pede confirmação e restaura em um banco ao lado do atual. O atual só é trocado se tudo der certo, com o site fora do ar por alguns segundos. Os dados substituídos ficam guardados até a próxima restauração. Todos precisam entrar de novo no painel.

A publicação por API volta desligada e os agendamentos que estavam na cópia são cancelados: você pode tê-los cancelado ou publicado depois dela. Confira o perfil da rede antes de ligar de novo.

**Perdeu a VPS inteira?** Em uma nova, siga os passos 1 a 4, mas em vez de rodar `gerar-env.sh` recoloque o seu `.env.production` guardado. Depois:

```bash
sudo chmod 600 .env.production && sudo scripts/vps/certificado.sh provisorio && sudo scripts/vps/compose.sh build --pull
```

```bash
sudo scripts/vps/restaurar.sh /caminho/do/ARQUIVO.tar.gpg
```

Aponte o domínio para o novo IP e refaça os passos 6 e 7.

## Política de atualização

| O quê | Quando | Como |
|---|---|---|
| Ubuntu | automático, todo dia | `unattended-upgrades`; reinicie a VPS quando existir `/var/run/reboot-required` |
| Docker | todo mês | `sudo apt update && sudo apt full-upgrade` |
| Imagens de base e dependências | todo mês, e em até 7 dias para falha grave | nova versão no repositório, com os testes passando; depois `atualizar.sh` |
| PostgreSQL 17, versões menores | junto com o item acima | trocar a tag em `docker-compose.prod.yml` |
| PostgreSQL 18 ou superior | planejado | exige migração do volume; **não** basta trocar a tag |

As versões estão fixas (`uv.lock`, `package-lock.json` e tags das imagens). Nada muda sem um commit.

```bash
cd /opt/affiliate-flow && sudo scripts/vps/atualizar.sh
```

Se a versão nova usar uma chave que falta no `.env.production`, acrescente-a depois, sem mudar as senhas, e suba de novo:

```bash
sudo scripts/vps/gerar-env.sh --completar && sudo scripts/vps/compose.sh up -d --wait
```

O `atualizar.sh` faz backup, baixa a versão nova, constrói, troca os containers e verifica o resultado. Há alguns segundos fora do ar. Se falhar, **ele não volta sozinho**: mostra os três comandos que devolvem a versão e os dados de antes.

Para conferir vulnerabilidades antes de publicar uma versão, no computador de desenvolvimento:

```bash
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image --severity HIGH,CRITICAL --ignore-unfixed affiliate-flow-api:prod
```

## Health checks

| Serviço | Verifica |
|---|---|
| nginx | responde na porta interna |
| web | `/healthz` |
| api | `/api/v1/health/ready`: banco, migrações e Redis |
| worker | responde ao `ping` do Celery |
| publicador | deu sinal de vida nos últimos 4 minutos |
| postgres, redis | aceitam conexões |

O Docker reinicia o serviço que **encerra**, não o que apenas fica "unhealthy". Para ser avisado de uma queda, cadastre `https://SEU_DOMINIO/api/v1/health/ready` em um monitor externo de sua escolha; o endereço não mostra dados.

## Dia a dia

| Para | Comando, em `/opt/affiliate-flow` |
|---|---|
| Ver o estado | `sudo scripts/vps/compose.sh ps` |
| Ver os logs | `sudo scripts/vps/compose.sh logs --tail 100 api worker nginx` |
| Conferir tudo | `sudo scripts/vps/verificar.sh` |
| Trocar a senha e encerrar as sessões | `sudo scripts/vps/compose.sh exec api python -m app.cli reset-password` |
| Desligar a verificação em duas etapas, se perdeu o celular e os códigos | `sudo scripts/vps/compose.sh exec api python -m app.cli disable-2fa` |
| Parar, mantendo os dados | `sudo scripts/vps/compose.sh down` |

`compose.sh down -v` **apaga todos os dados**.

## Problemas comuns

**O certificado não é emitido**: confira o registro A, se não há AAAA e se a porta 80 está aberta também no firewall do provedor.

**"429" ao entrar**: muitas tentativas. Espere 15 minutos.

**"port is already allocated"**: outro servidor web usa a porta 80 ou 443. Descubra qual com `sudo ss -ltnp`.

**"Pool overlaps with other one on this address space"**: mude `EDGE_SUBNET` no `.env.production` para outra faixa livre, como `172.31.240.0/28`.

**A construção é interrompida sem explicação**: faltou memória. Confira a memória de troca do passo 1.
