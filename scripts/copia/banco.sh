#!/bin/sh
# Lado do banco na cópia de segurança. Roda na imagem do PostgreSQL, chamado por
# scripts/backup.ps1 e scripts/restaurar.ps1. /trabalho é um volume temporário.
set -euo pipefail
# Mensagens sem acentos: o PowerShell 5.1 pode trocar os caracteres.
umask 077
fail() { echo "ERRO: $*" >&2; exit 1; }
sql() { psql -X -q -tA -v ON_ERROR_STOP=1 "$@"; }

case ${1:-} in
  copiar)
    # Sobra de uma execução interrompida.
    find /trabalho -mindepth 1 -delete
    pg_dump -d affiliate_flow -Fc -f /trabalho/banco.dump
    pg_restore --list /trabalho/banco.dump > /tmp/lista.txt
    grep -q "TABLE DATA public products" /tmp/lista.txt || fail "A copia do banco saiu incompleta."
    {
      echo "criado=$(date -u +%FT%TZ)"
      echo "migracao=$(sql -d affiliate_flow -c 'SELECT version_num FROM alembic_version')"
      echo "produtos=$(sql -d affiliate_flow -c 'SELECT count(*) FROM products')"
    } > /trabalho/informacoes.txt
    ;;

  preparar)
    # Restaura ao lado do banco atual, que continua intacto.
    migration=$(sed -n 's/^migracao=//p' /trabalho/informacoes.txt)
    case $migration in [0-9][0-9][0-9][0-9]) ;; *) fail "A copia nao informa a versao do banco." ;; esac
    set -- /versoes/"$migration"_*
    [ -e "$1" ] ||
      fail "Esta copia foi feita por uma versao mais nova do sistema. Atualize o projeto e tente de novo."
    sql -d postgres -c 'DROP DATABASE IF EXISTS affiliate_flow_novo WITH (FORCE)'
    sql -d postgres -c 'CREATE DATABASE affiliate_flow_novo'
    sql -d postgres -c 'REVOKE ALL ON DATABASE affiliate_flow_novo FROM PUBLIC' \
      -c 'GRANT CONNECT ON DATABASE affiliate_flow_novo TO affiliate_owner, affiliate_app'
    pg_restore -d affiliate_flow_novo --exit-on-error --single-transaction /trabalho/banco.dump
    excess=$(sql -d affiliate_flow_novo -c "SELECT has_table_privilege('affiliate_app', 'products', 'DELETE')
      OR has_schema_privilege('affiliate_app', 'public', 'CREATE')")
    [ "$excess" = f ] || fail "As permissoes do banco restaurado nao conferem."
    # Quem estava com a sessão aberta na data da cópia precisa entrar de novo.
    sql -d affiliate_flow_novo -c 'TRUNCATE admin_sessions'
    sql -d affiliate_flow_novo -f /scripts/depois-de-restaurar.sql
    ;;

  trocar)
    [ "$(sql -d postgres -c "SELECT count(*) FROM pg_database WHERE datname = 'affiliate_flow_novo'")" = 1 ] ||
      fail "O banco restaurado nao foi preparado."
    sql -d postgres -c 'DROP DATABASE IF EXISTS affiliate_flow_anterior WITH (FORCE)'
    sql -d postgres --single-transaction \
      -c 'ALTER DATABASE affiliate_flow RENAME TO affiliate_flow_anterior' \
      -c 'ALTER DATABASE affiliate_flow_novo RENAME TO affiliate_flow'
    ;;

  limpar) find /trabalho -mindepth 1 -delete ;;

  *) fail "Operacao desconhecida." ;;
esac
