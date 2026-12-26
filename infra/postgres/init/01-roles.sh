#!/bin/sh
# Roda uma única vez, na criação do volume do PostgreSQL.
#   affiliate_owner: dono do schema, usado apenas pelas migrações.
#   affiliate_app:   usado pela API e pelo worker; lê e grava linhas, não altera a estrutura.
set -eu
: "${DB_OWNER_PASSWORD:?defina DB_OWNER_PASSWORD}"
: "${DB_APP_PASSWORD:?defina DB_APP_PASSWORD}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv db POSTGRES_DB
\getenv owner_password DB_OWNER_PASSWORD
\getenv app_password DB_APP_PASSWORD

CREATE ROLE affiliate_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'owner_password';
CREATE ROLE affiliate_app   LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';

REVOKE ALL ON DATABASE postgres, template1, :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO affiliate_owner, affiliate_app;

ALTER SCHEMA public OWNER TO affiliate_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO affiliate_app;

ALTER DEFAULT PRIVILEGES FOR ROLE affiliate_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO affiliate_app;
ALTER DEFAULT PRIVILEGES FOR ROLE affiliate_owner IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO affiliate_app;
SQL
