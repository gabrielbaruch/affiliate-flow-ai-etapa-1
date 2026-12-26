#!/usr/bin/env bash
# Cria o .env.production com senhas aleatórias. Uso: gerar-env.sh ofertas.seudominio.com.br
# Em uma instalação existente, só acrescenta chaves novas: gerar-env.sh --completar
source "$(dirname "$0")/comum.sh"
domain=${1:-}
if [ "$domain" = --completar ]; then
  require_env
  for name in CONNECTIONS_KEY TOTP_ENCRYPTION_KEY; do
    [ -z "$(setting "$name")" ] || continue
    # A última linha vale: uma vazia, mais acima, não atrapalha.
    printf '\n%s=%s\n' "$name" "$(openssl rand -hex 32)" >> "$ENV_FILE"
    info "Acrescentada: $name"
  done
  info "Arquivo completo. As senhas atuais não mudaram."
  exit 0
fi
[[ $domain =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] ||
  fail "Informe o domínio, sem https://. Ex.: gerar-env.sh ofertas.seudominio.com.br"
[ ! -e "$ENV_FILE" ] || fail "$ENV_FILE já existe. Senhas novas não abririam o banco atual; nada foi alterado."

content=$(while IFS= read -r line; do
  case $line in
    *=__GERAR__) echo "${line%__GERAR__}$(openssl rand -hex 32)" ;;
    *=__DOMINIO__) echo "${line%__DOMINIO__}$domain" ;;
    *) echo "$line" ;;
  esac
done < .env.production.example)
(set -o noclobber; echo "$content" > "$ENV_FILE")
chmod 600 "$ENV_FILE"
info "Criado: $ENV_FILE"
echo "Guarde uma cópia deste arquivo fora da VPS. Sem BACKUP_PASSPHRASE, os backups não abrem."
