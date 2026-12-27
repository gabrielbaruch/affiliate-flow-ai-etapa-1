#!/bin/sh
# Mantém o caminho cifrado entre este computador e a ponte. Quem abre é o computador.
# "chave" cria a chave do túnel, se faltar, e mostra só a parte pública.
set -eu
key=/chave/id_ed25519

if [ "${1:-}" = chave ]; then
  [ -f "$key" ] || ssh-keygen -q -t ed25519 -N '' -C affiliate-flow-tunel -f "$key"
  cat "$key.pub"
  exit 0
fi

: "${PONTE_IP:?}" "${PONTE_HOST_KEY:?}"
# A identidade da ponte foi guardada na instalação; outra máquina no lugar dela é recusada.
echo "$PONTE_IP $PONTE_HOST_KEY" > /tmp/known_hosts
while true; do
  rm -f /tmp/controle
  ssh -N -M -S /tmp/controle -i "$key" -F /dev/null \
    -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile=/tmp/known_hosts -o ExitOnForwardFailure=yes \
    -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    -R 127.0.0.1:9080:portaria:80 "tunel@$PONTE_IP" || true
  echo "Sem ligação com a ponte. Nova tentativa em 5 segundos."
  sleep 5
done
