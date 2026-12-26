#!/usr/bin/env bash
# Certificado HTTPS.
#   certificado.sh provisorio        autoassinado, para a primeira subida
#   certificado.sh ensaiar <e-mail>  confere se o Let's Encrypt chega aqui; não emite nada
#   certificado.sh emitir <e-mail>   Let's Encrypt; exige o domínio apontando para a VPS
#   certificado.sh renovar           renova se estiver na hora; agende duas vezes por dia
source "$(dirname "$0")/comum.sh"
require_env
domain=$(setting DOMAIN)
# Opções extras do certbot, como --staging para ensaiar.
read -ra extra <<<"${ACME_ARGS:-}"

in_certbot() { compose run --rm -T --no-deps --entrypoint sh certbot -ec "$1"; }
fingerprint() { in_certbot "sha256sum /etc/letsencrypt/live/$domain/fullchain.pem | cut -d' ' -f1"; }

install_and_reload() {
  # Confere o par antes de trocar o que está em uso.
  in_certbot "
    live=/etc/letsencrypt/live/$domain
    [ \"\$(openssl x509 -in \$live/fullchain.pem -noout -pubkey)\" = \"\$(openssl pkey -in \$live/privkey.pem -pubout)\" ]
    cp \$live/fullchain.pem /tls/fullchain.pem.new; cp \$live/privkey.pem /tls/privkey.pem.new
    chmod 600 /tls/privkey.pem.new
    mv /tls/fullchain.pem.new /tls/fullchain.pem; mv /tls/privkey.pem.new /tls/privkey.pem"
  compose exec -T nginx nginx -t -q
  compose exec -T nginx nginx -s reload
}

email=${2:-}
request() {
  [[ $email == *@*.* ]] || fail "Informe um e-mail para a conta do Let's Encrypt."
  compose run --rm -T --no-deps certbot certonly --webroot -w /var/www/acme -d "$domain" \
    --email "$email" --agree-tos --no-eff-email --non-interactive "$@" "${extra[@]}"
}

case ${1:-} in
  provisorio)
    in_certbot "
      if [ -s /tls/fullchain.pem ]; then echo 'Já existe um certificado; nada foi alterado.'; exit 0; fi
      openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj '/CN=$domain' \
        -addext 'subjectAltName=DNS:$domain' -keyout /tls/privkey.pem -out /tls/fullchain.pem 2>/dev/null
      chmod 600 /tls/privkey.pem
      echo 'Certificado provisório criado. O navegador vai avisar que não confia nele.'"
    ;;
  ensaiar)
    info "Ensaiando o pedido do certificado de $domain"
    request --dry-run
    ;;
  emitir)
    info "Pedindo o certificado de $domain"
    request --keep-until-expiring
    install_and_reload
    info "Certificado instalado."
    ;;
  renovar)
    before=$(fingerprint)
    compose run --rm -T --no-deps certbot renew --non-interactive --quiet "${extra[@]}"
    if [ "$before" != "$(fingerprint)" ]; then
      install_and_reload
      info "Certificado renovado."
    fi
    ;;
  *) fail "Uso: certificado.sh provisorio | ensaiar <e-mail> | emitir <e-mail> | renovar" ;;
esac
