#!/usr/bin/env bash
# Prepara um Ubuntu 24.04 novo e deixa o sistema no ar, com HTTPS.
# Uso: sudo scripts/vps/instalar.sh
# Pode ser rodado de novo: o que já está pronto é mantido. Nenhuma senha ou dado existente muda.
source "$(dirname "$0")/comum.sh"
# Arquivos do sistema precisam ser legíveis; os que têm senhas ganham a própria permissão.
umask 022

ask() { # variável, pergunta, formato, ajuda
  local answer
  while true; do
    read -rp "$2: " answer || fail "Rode em um terminal, sem redirecionar a entrada."
    answer=${answer//[[:space:]]/}
    if [[ $answer =~ $3 ]]; then
      printf -v "$1" '%s' "$answer"
      return
    fi
    echo "  $4"
  done
}
step() { printf '\n==> %s\n' "$*"; }

check_machine() {
  [ "$(id -u)" = 0 ] || fail "Rode com sudo."
  # shellcheck source=/dev/null
  [ "$(. /etc/os-release && echo "$ID $VERSION_ID")" = "ubuntu 24.04" ] ||
    fail "Este instalador é para o Ubuntu 24.04."
  case $(uname -m) in
    x86_64 | aarch64) ;;
    *) fail "Processador não suportado: $(uname -m)." ;;
  esac
  local memory disk
  memory=$(awk '/^MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
  disk=$(df --output=avail -BG "$ROOT" | tail -n 1 | tr -dc 0-9)
  [ "$memory" -ge 3500 ] || fail "Memória insuficiente: ${memory} MB. São necessários 4 GB."
  [ "$disk" -ge 20 ] || [ -f "$ENV_FILE" ] || fail "Disco insuficiente: ${disk} GB livres. São necessários 20 GB."
}

# Em um servidor recém-criado, as atualizações automáticas podem estar usando o apt.
apt_get() { apt-get -o DPkg::Lock::Timeout=600 -q "$@"; }

install_packages() {
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  apt_get update
  apt_get -y upgrade
  apt_get -y install ca-certificates cron curl git gnupg logrotate openssl unattended-upgrades
  printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
    > /etc/apt/apt.conf.d/20auto-upgrades
  if ! docker compose version >/dev/null 2>&1; then
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" \
      > /etc/apt/sources.list.d/docker.list
    apt_get update
    apt_get -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  fi
  systemctl enable --now docker cron
}

add_swap() {
  if [ -n "$(swapon --show --noheadings)" ]; then return; fi
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
}

protect_server() {
  # Só desliga a entrada por senha quando já existe uma chave que funciona no lugar dela.
  local home
  home=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)
  if [ -s "$home/.ssh/authorized_keys" ]; then
    printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' \
      > /etc/ssh/sshd_config.d/00-affiliate-flow.conf
    sshd -t
    systemctl try-reload-or-restart ssh
  else
    echo "AVISO: a entrada por senha no servidor continua ligada, porque não há chave SSH."
  fi
  if grep -qs -- '-A INPUT -j REJECT' /etc/iptables/rules.v4; then
    # A imagem da Oracle já vem fechada, só com SSH. O Docker abre 80 e 443 sozinho, e
    # misturar o ufw com essas regras pode trancar o servidor.
    echo "O firewall da Oracle já está ativo e foi mantido."
  else
    apt_get -y install ufw
    ufw allow OpenSSH
    ufw allow 80/tcp
    ufw allow 443/tcp
    ufw --force enable
  fi
}

schedule() {
  cat > /etc/cron.d/affiliate-flow <<EOF
17 3 * * *    root $ROOT/scripts/vps/backup.sh >> /var/log/affiliate-flow.log 2>&1
41 5,17 * * * root $ROOT/scripts/vps/certificado.sh renovar >> /var/log/affiliate-flow.log 2>&1
7 8 * * *     root $ROOT/scripts/vps/verificar.sh >> /var/log/affiliate-flow.log 2>&1
EOF
  printf '/var/log/affiliate-flow.log {\n  monthly\n  rotate 6\n  compress\n  missingok\n  create 600 root root\n}\n' \
    > /etc/logrotate.d/affiliate-flow
}

domain='' email=''
check_machine
if [ -f "$ENV_FILE" ]; then
  domain=$(setting DOMAIN)
  echo "Continuando a instalação de $domain."
else
  ask domain "Endereço do site, sem https:// (ex.: minhasofertas.duckdns.org)" \
    '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$' "Use letras minúsculas, sem barra e sem https://."
fi
echo "O certificado HTTPS é do Let's Encrypt, gratuito. Informar o e-mail aceita os termos dele:"
echo "https://letsencrypt.org/repository/"
ask email "Seu e-mail, para avisos do certificado" '^[^@]+@[^@]+\.[^@]+$' "Confira o e-mail."

step "1/6 Programas e atualizações do servidor"
install_packages
add_swap
step "2/6 Proteção do servidor"
protect_server

step "3/6 Endereço"
[ -n "$(getent ahostsv4 "$domain")" ] ||
  fail "$domain ainda não aponta para lugar nenhum. Aponte para o IP deste servidor e rode de novo."
echo "$domain aponta para $(getent ahostsv4 "$domain" | awk 'NR == 1 {print $1}')."

step "4/6 Construindo e ligando o sistema (é a parte demorada)"
if [ -f "$ENV_FILE" ]; then
  scripts/vps/gerar-env.sh --completar
else
  scripts/vps/gerar-env.sh "$domain"
fi
scripts/vps/certificado.sh provisorio
compose build --pull
compose up -d --wait

step "5/6 Certificado HTTPS"
# Ensaio antes do pedido real, que tem limite de tentativas.
scripts/vps/certificado.sh ensaiar "$email" ||
  fail "O endereço não chega a este servidor. Confira se $domain aponta para o IP público dele e se as portas 80 e 443 estão liberadas no painel do provedor. Depois rode de novo."
scripts/vps/certificado.sh emitir "$email"

step "6/6 Administrador, cópia diária e conferência"
if [ "$(psql_admin -d affiliate_flow -c 'SELECT count(*) FROM admin_users')" = 0 ]; then
  echo "Crie o administrador do painel. Use uma senha longa, diferente das outras que você tem."
  until compose exec api python -m app.cli create-admin; do echo "Tente de novo."; done
fi
schedule
scripts/vps/backup.sh
scripts/vps/verificar.sh

echo
echo "Pronto: https://$domain"
echo "1. Entre e ative a verificação em duas etapas em Segurança."
echo "2. Guarde o conteúdo de $ENV_FILE em um gerenciador de senhas. Sem ele, os backups não abrem."
