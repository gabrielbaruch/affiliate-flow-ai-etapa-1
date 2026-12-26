#!/usr/bin/env bash
# Backup cifrado do banco e dos vídeos, com conferência. Agende uma vez por dia.
source "$(dirname "$0")/comum.sh"
require_env
lock
directory=$(setting BACKUP_DIR /var/backups/affiliate-flow)
[[ $directory == /*[!/] ]] || fail "BACKUP_DIR precisa ser um caminho completo."
keep=$(setting BACKUP_KEEP 14)
[[ $keep =~ ^[1-9][0-9]*$ ]] || fail "BACKUP_KEEP inválido."
passphrase=$(setting BACKUP_PASSPHRASE)
[ ${#passphrase} -ge 24 ] || fail "BACKUP_PASSPHRASE precisa de 24 caracteres."
command -v gpg >/dev/null || fail "Instale o gpg: sudo apt install gnupg"

mkdir -p "$directory"
name=affiliate-flow-$(date -u +%Y%m%dT%H%M%SZ)
work=$(mktemp -d "$directory/.parcial.XXXXXX")
trap 'rm -rf -- "${work:?}"' EXIT

# O dobro do que será copiado: os arquivos abertos e o pacote cifrado convivem por um momento.
database=$(psql_admin -d affiliate_flow -c "SELECT pg_database_size('affiliate_flow')")
videos=$(compose exec -T api du -sb /srv/videos | cut -f1)
free=$(df --output=avail -B1 "$directory" | tail -n 1)
[ "$free" -gt $((2 * (database + videos))) ] || fail "Espaço insuficiente em $directory."

info "Banco"
compose exec -T postgres pg_dump -U postgres -d affiliate_flow -Fc > "$work/banco.dump"
compose exec -T postgres pg_restore --list < "$work/banco.dump" > "$work/lista.txt"
grep -q "TABLE DATA public products" "$work/lista.txt" || fail "O arquivo do banco está incompleto."
info "Vídeos"
compose exec -T api tar -C /srv/videos --exclude='*.part' --exclude=./.anterior -cf - . > "$work/videos.tar"
tar -tf "$work/videos.tar" >/dev/null
{
  echo "criado=$(date -u +%FT%TZ)"
  echo "versao=$(git rev-parse --short HEAD 2>/dev/null || echo desconhecida)"
  echo "migracao=$(psql_admin -d affiliate_flow -c 'SELECT version_num FROM alembic_version')"
} > "$work/informacoes.txt"
(cd "$work" && sha256sum banco.dump videos.tar informacoes.txt > SHA256SUMS)

info "Cifrando"
tar -C "$work" -cf - banco.dump videos.tar informacoes.txt SHA256SUMS |
  gpg --batch --quiet --symmetric --cipher-algo AES256 --compress-algo none --pinentry-mode loopback \
    --passphrase-fd 3 --output "$work/pacote.gpg" 3<<<"$passphrase"
# Relê o pacote do disco: um backup que não abre não conta como feito.
gpg --batch --quiet --decrypt --pinentry-mode loopback --passphrase-fd 3 "$work/pacote.gpg" 3<<<"$passphrase" |
  tar -xOf - SHA256SUMS > "$work/relido"
cmp -s "$work/relido" "$work/SHA256SUMS" || fail "O pacote cifrado não confere."
mv "$work/pacote.gpg" "$directory/$name.tar.gpg"

# Só apaga os antigos depois que o novo está pronto.
find "$directory" -maxdepth 1 -name 'affiliate-flow-*.tar.gpg' -printf '%f\n' | sort -r |
  tail -n +$((keep + 1)) | while IFS= read -r old; do rm -f -- "${directory:?}/${old:?}"; done
info "Pronto: $directory/$name.tar.gpg ($(du -h "$directory/$name.tar.gpg" | cut -f1))"
