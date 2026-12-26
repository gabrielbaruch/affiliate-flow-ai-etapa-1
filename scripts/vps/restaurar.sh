#!/usr/bin/env bash
# Restaura um backup. Uso: restaurar.sh <arquivo.tar.gpg> [--conferir] [--sim]
#   --conferir  só abre e verifica o arquivo; não muda nada
#   --sim       não pergunta antes de trocar os dados
# O banco atual só é trocado depois que o novo foi restaurado e conferido ao lado dele.
source "$(dirname "$0")/comum.sh"
require_env
file=${1:-}
[ -f "$file" ] || fail "Uso: restaurar.sh <arquivo.tar.gpg> [--conferir] [--sim]"
shift
check_only=false confirmed=false
for option in "$@"; do
  case $option in
    --conferir) check_only=true ;;
    --sim) confirmed=true ;;
    *) fail "Opção desconhecida: $option" ;;
  esac
done
lock

directory=$(setting BACKUP_DIR /var/backups/affiliate-flow)
[[ $directory == /*[!/] ]] || fail "BACKUP_DIR precisa ser um caminho completo."
mkdir -p "$directory"
work=$(mktemp -d "$directory/.restauracao.XXXXXX")
trap 'rm -rf -- "${work:?}"' EXIT

info "Abrindo e conferindo o arquivo"
passphrase=$(setting BACKUP_PASSPHRASE)
gpg --batch --quiet --decrypt --pinentry-mode loopback --passphrase-fd 3 "$file" 3<<<"$passphrase" |
  tar -C "$work" -xf - banco.dump videos.tar informacoes.txt SHA256SUMS ||
  fail "Não foi possível abrir. Confira BACKUP_PASSPHRASE e o arquivo."
(cd "$work" && sha256sum --quiet -c SHA256SUMS) || fail "O conteúdo está danificado."
cat "$work/informacoes.txt"
if $check_only; then
  info "Arquivo íntegro. Nada foi alterado."
  exit 0
fi

if ! $confirmed; then
  echo "Os dados atuais serão trocados pelos do backup. O site fica fora do ar durante a troca."
  read -r -p "Digite RESTAURAR para continuar: " answer
  [ "$answer" = RESTAURAR ] || fail "Cancelado. Nada foi alterado."
fi

compose up -d --wait postgres redis
info "Restaurando em um banco separado"
psql_admin -d postgres -c 'DROP DATABASE IF EXISTS affiliate_flow_novo WITH (FORCE)'
psql_admin -d postgres -c 'CREATE DATABASE affiliate_flow_novo'
psql_admin -d postgres -c 'REVOKE ALL ON DATABASE affiliate_flow_novo FROM PUBLIC' \
  -c 'GRANT CONNECT ON DATABASE affiliate_flow_novo TO affiliate_owner, affiliate_app'
# As permissões de cada tabela vêm no próprio backup.
compose exec -T postgres pg_restore -U postgres -d affiliate_flow_novo --exit-on-error --single-transaction \
  < "$work/banco.dump"
excess=$(psql_admin -d affiliate_flow_novo -c "SELECT has_table_privilege('affiliate_app', 'products', 'DELETE')
  OR has_schema_privilege('affiliate_app', 'public', 'CREATE')")
[ "$excess" = f ] || fail "As permissões do banco restaurado não conferem. O banco atual não foi alterado."
# Quem estava com a sessão aberta na data do backup precisa entrar de novo.
psql_admin -d affiliate_flow_novo -c 'TRUNCATE admin_sessions'
psql_admin -d affiliate_flow_novo < scripts/copia/depois-de-restaurar.sql

info "Trocando os dados"
compose stop nginx web api worker publicador
psql_admin -d postgres -c 'DROP DATABASE IF EXISTS affiliate_flow_anterior WITH (FORCE)'
psql_admin -d postgres --single-transaction \
  -c 'ALTER DATABASE affiliate_flow RENAME TO affiliate_flow_anterior' \
  -c 'ALTER DATABASE affiliate_flow_novo RENAME TO affiliate_flow'
# A fila guarda pedidos do banco antigo.
compose exec -T redis redis-cli FLUSHALL >/dev/null
compose run --rm -T --no-deps --entrypoint sh api -ec '
  cd /srv/videos
  rm -rf .anterior .novo
  mkdir .anterior .novo
  tar -C .novo -xf -
  find . -maxdepth 1 -type f -exec mv {} .anterior/ \;
  find .novo -maxdepth 1 -type f -exec mv {} . \;
  rm -rf .novo' < "$work/videos.tar"

info "Subindo o sistema (migrações novas são aplicadas aqui)"
compose up -d --wait
info "Restauração concluída. Confira o painel."
echo "Os dados de antes ficam guardados até a próxima restauração: banco affiliate_flow_anterior e pasta .anterior dos vídeos."
