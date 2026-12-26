#!/usr/bin/env bash
# Confere o sistema em produção. Sai com erro se algo estiver errado; serve para agendamento.
source "$(dirname "$0")/comum.sh"
require_env
domain=$(setting DOMAIN)
directory=$(setting BACKUP_DIR /var/backups/affiliate-flow)
https_port=${HTTPS_PORT:-443} http_port=${HTTP_PORT:-80}
base=https://$domain:$https_port
failures=0

check() { # nome, comando...
  local name=$1
  shift
  if "$@" >/dev/null 2>&1; then
    echo "[OK]    $name"
  else
    echo "[FALHA] $name"
    failures=$((failures + 1))
  fi
}
request() {
  curl -s --noproxy '*' --max-time 20 --resolve "$domain:$https_port:127.0.0.1" --resolve "$domain:$http_port:127.0.0.1" "$@"
}
status() { [ "$(request -k -o /dev/null -w '%{http_code}' "$2")" = "$1" ]; }
header() { request -k -D - -o /dev/null "$base$1" | grep -i "$2"; }
trusted() { request ${CURL_CA:+--cacert "$CURL_CA"} -o /dev/null "$base/healthz"; }

services_ok() {
  local service state
  for service in postgres redis api worker publicador saida web nginx; do
    state=$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q "$service")") || return 1
    [ "$state" = healthy ] || return 1
  done
}
only_nginx_publishes() {
  local service container
  for service in postgres redis api worker publicador web; do
    container=$(compose ps -q "$service")
    if [ -n "$container" ] && [ -n "$(docker port "$container")" ]; then return 1; fi
  done
}
certificate_lasts() {
  compose exec -T nginx cat /etc/nginx/tls/fullchain.pem | openssl x509 -noout -checkend $((10 * 86400))
}
recent_backup() {
  [ -n "$(find "$directory" -maxdepth 1 -name 'affiliate-flow-*.tar.gpg' -mmin -1560 -size +0)" ]
}
disk_ok() { [ "$(df --output=pcent "$ROOT" | tail -n 1 | tr -dc 0-9)" -lt 85 ]; }

check "Todos os serviços saudáveis" services_ok
check "Só o Nginx abre portas" only_nginx_publishes
check "Banco, migrações e Redis" status 200 "$base/api/v1/health/ready"
check "Tela de login" status 200 "$base/login"
check "Painel sem login redireciona" status 307 "$base/produtos"
check "API sem login recusa" status 401 "$base/api/v1/products"
check "Documentação da API fechada" status 404 "$base/openapi.json"
check "HTTP vai para HTTPS" status 301 "http://$domain:$http_port/ofertas"
check "HSTS ativo" header /login '^strict-transport-security:'
check "Política de conteúdo ativa" header /login '^content-security-policy:.*nonce-'
check "Certificado confiável" trusted
check "Certificado vale por mais de 10 dias" certificate_lasts
check "Backup nas últimas 26 horas" recent_backup
check "Disco abaixo de 85%" disk_ok
[ "$failures" -eq 0 ] || fail "$failures verificação(ões) falharam."
echo "Tudo certo."
