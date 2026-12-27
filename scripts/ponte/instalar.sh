#!/usr/bin/env bash
# Prepara o servidor pequeno que recebe a internet e repassa ao computador. Rode com sudo:
#   instalar.sh <endereço> <e-mail> "<chave pública do túnel>"
# Quem chama é o scripts/ponte.ps1. Pode ser rodado de novo. Nenhum dado do sistema fica aqui.
set -euo pipefail
umask 022
# A saída normal leva só a identidade deste servidor; o andamento vai para a tela.
exec 3>&1 1>&2

step() { printf '\n==> %s\n' "$*"; }
fail() { echo "ERRO: $*"; exit 1; }

domain=${1:-} email=${2:-} tunnel_key=${3:-}
[[ $domain =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] || fail "Endereço inválido."
[[ $email =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]] || fail "E-mail inválido."
[[ $tunnel_key =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+(\ [A-Za-z0-9._-]+)?$ ]] || fail "Chave do túnel inválida."
[ "$(id -u)" = 0 ] || fail "Rode com sudo."
# shellcheck source=/dev/null
[ "$(. /etc/os-release && echo "$ID $VERSION_ID")" = "ubuntu 24.04" ] || fail "A ponte precisa do Ubuntu 24.04."
# Um IP trocado não pode mexer em outro servidor, como o de uma VPN.
if [ ! -f /etc/nginx/conf.d/ponte.conf ] && { command -v docker wg openvpn nginx apache2 caddy >/dev/null ||
  [ -n "$(ss -Hltun '( sport = :80 or sport = :443 or sport = :51820 or sport = :1194 )')" ]; }; then
  fail "Este servidor já tem outro uso. A ponte precisa de um servidor só dela."
fi

step "1/4 Programas (em um servidor pequeno, demora alguns minutos)"
if [ -z "$(swapon --show --noheadings)" ]; then
  fallocate -l 1G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
apt_get() { apt-get -o DPkg::Lock::Timeout=600 -q "$@"; }
apt_get update
apt_get -y upgrade
apt_get -y install ca-certificates certbot nginx-light openssl unattended-upgrades
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
  > /etc/apt/apt.conf.d/20auto-upgrades

step "2/4 Proteção"
id tunel >/dev/null 2>&1 || useradd --create-home --shell /usr/sbin/nologin tunel
install -d -o tunel -g tunel -m 700 /home/tunel/.ssh
# Esta chave só serve para o túnel: não abre terminal nem copia arquivos.
echo "restrict,port-forwarding,permitlisten=\"127.0.0.1:9080\" $tunnel_key" > /home/tunel/.ssh/authorized_keys
chown tunel:tunel /home/tunel/.ssh/authorized_keys
chmod 600 /home/tunel/.ssh/authorized_keys
cat > /etc/ssh/sshd_config.d/00-ponte.conf <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
Match User tunel
    AllowTcpForwarding remote
    PermitListen 127.0.0.1:9080
    PermitOpen none
    AllowAgentForwarding no
    X11Forwarding no
    PermitTTY no
    ForceCommand /usr/sbin/nologin
    ClientAliveInterval 15
    ClientAliveCountMax 3
Match all
CONF
sshd -t
systemctl try-reload-or-restart ssh
# A imagem da Oracle recusa tudo, menos o SSH.
if grep -qs -- '-A INPUT -j REJECT' /etc/iptables/rules.v4; then
  for port in 80 443; do
    iptables -C INPUT -p tcp --dport "$port" -j ACCEPT 2>/dev/null ||
      iptables -I INPUT 1 -p tcp --dport "$port" -j ACCEPT
  done
  netfilter-persistent save
fi

step "3/4 Certificado HTTPS"
install -d /var/www/acme /var/www/ponte
cat > /var/www/ponte/desligado.html <<'HTML'
<!doctype html>
<html lang="pt-BR">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Página fora do ar</title>
<style>body{margin:20vh auto;max-width:30rem;padding:0 1.5rem;font:1.1rem/1.5 "Segoe UI",system-ui,sans-serif;color-scheme:light dark}</style>
<h1>Página fora do ar no momento</h1>
<p>Tente de novo mais tarde.</p>
</html>
HTML
rm -f /etc/nginx/sites-enabled/default
printf 'server_tokens off;\n' > /etc/nginx/conf.d/00-geral.conf
sed -i 's/^\(\s*\)server_tokens /\1# server_tokens /' /etc/nginx/nginx.conf
http_only() {
  cat <<CONF
server {
    listen 80 default_server;
    server_name _;
    return 444;
}
server {
    listen 80;
    server_name $domain;
    location ^~ /.well-known/acme-challenge/ {
        root /var/www/acme;
        default_type text/plain;
    }
    location / { return 301 https://$domain\$request_uri; }
}
CONF
}
if [ ! -s "/etc/letsencrypt/live/$domain/fullchain.pem" ]; then http_only > /etc/nginx/conf.d/ponte.conf; fi
nginx -t
systemctl enable --now nginx
systemctl reload nginx
request() {
  certbot certonly --webroot -w /var/www/acme -d "$domain" --email "$email" --agree-tos \
    --no-eff-email --non-interactive "$@"
}
if [ ! -s "/etc/letsencrypt/live/$domain/fullchain.pem" ]; then
  # Ensaio antes do pedido real, que tem limite de tentativas.
  request --dry-run ||
    fail "O endereço não chega a este servidor. Confira o IP no DuckDNS e as portas 80 e 443 no painel da Oracle. Depois rode de novo."
fi
# A renovação é feita sozinha pelo certbot.timer.
request --keep-until-expiring --deploy-hook "systemctl reload nginx"

step "4/4 Repasse para o computador"
{
  http_only
  cat <<CONF
server {
    listen 443 ssl default_server;
    server_name _;
    ssl_reject_handshake on;
}
server {
    listen 443 ssl http2;
    server_name $domain;
    ssl_certificate /etc/letsencrypt/live/$domain/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$domain/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:tls:2m;
    ssl_session_timeout 1d;
    ssl_session_tickets off;
    # Sem a consulta da URL nos registros; os limites por visitante ficam no computador.
    access_log off;
    client_max_body_size 51m;
    client_header_timeout 15s;

    location / {
        proxy_pass http://127.0.0.1:9080;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host \$host;
        # Substitui, em vez de somar: o valor enviado pelo visitante é descartado.
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header Forwarded "";
        proxy_request_buffering off;
        proxy_max_temp_file_size 0;
        proxy_connect_timeout 5s;
        proxy_read_timeout 180s;
        error_page 502 504 =503 /desligado.html;
    }
    location = /desligado.html {
        internal;
        root /var/www/ponte;
        add_header Cache-Control "no-store" always;
        add_header Retry-After "300" always;
    }
}
CONF
} > /etc/nginx/conf.d/ponte.conf
nginx -t
systemctl reload nginx
echo "Ponte pronta em $domain."
cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub >&3
