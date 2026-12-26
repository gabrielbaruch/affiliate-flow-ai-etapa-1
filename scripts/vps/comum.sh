# shellcheck shell=bash
# Funções usadas pelos demais scripts. Não rode este arquivo sozinho.
set -Eeuo pipefail
umask 077
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
ENV_FILE=${ENV_FILE:-$ROOT/.env.production}
cd "$ROOT"

fail() { echo "ERRO: $*" >&2; exit 1; }
info() { echo "==> $*"; }

compose() {
  local files=(-f docker-compose.prod.yml)
  # Ajustes locais opcionais, fora do Git.
  [ -z "${COMPOSE_EXTRA:-}" ] || files+=(-f "$COMPOSE_EXTRA")
  docker compose --env-file "$ENV_FILE" "${files[@]}" "$@"
}

# Lê uma variável do arquivo sem executá-lo.
setting() {
  local value
  value=$(sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1)
  echo "${value:-${2:-}}"
}

require_env() {
  [ -f "$ENV_FILE" ] || fail "Falta $ENV_FILE. Rode scripts/vps/gerar-env.sh."
  if grep -qE '^[A-Z_]+=__(GERAR|DOMINIO)__' "$ENV_FILE"; then
    fail "Há valores não preenchidos em $ENV_FILE."
  fi
  [ "$(stat -c %a "$ENV_FILE")" = 600 ] || fail "Proteja as senhas: chmod 600 $ENV_FILE"
}

# Impede backup, restauração e atualização ao mesmo tempo.
lock() {
  [ -z "${AFFILIATE_LOCKED:-}" ] || return 0
  exec 9>"$ROOT/.vps.lock"
  flock -n 9 || fail "Outra operação está em andamento."
  export AFFILIATE_LOCKED=1
}

psql_admin() { compose exec -T postgres psql -v ON_ERROR_STOP=1 -qAtX -U postgres "$@"; }
