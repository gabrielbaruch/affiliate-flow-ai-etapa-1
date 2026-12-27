#!/usr/bin/env bash
# Tenta criar o servidor gratuito da Oracle até haver vaga. Rode no Cloud Shell do painel:
#   bash criar-servidor.sh          servidor para o sistema inteiro (ARM, 6 GB)
#   bash criar-servidor.sh ponte    servidor pequeno, que só repassa ao computador
# Precisa do arquivo oracle.pub na mesma pasta. Cria um único servidor e para.
set -euo pipefail
cd "$(dirname "$0")"

NETWORK=affiliate-flow
KEY=oracle.pub
case ${1:-sistema} in
  sistema) NAME=affiliate-flow SHAPE=VM.Standard.A1.Flex DISK_GB=100 SIZES="2 1" MAX_OTHERS=0 ;;
  ponte) NAME=affiliate-ponte SHAPE=VM.Standard.E2.1.Micro DISK_GB=50 SIZES="1" MAX_OTHERS=1 ;;
  *) echo "Uso: criar-servidor.sh [ponte]" >&2; exit 1 ;;
esac
FREE_DISK_GB=200
HOURS=10
BETWEEN_TRIES=20
BETWEEN_ROUNDS=300

say() { echo "$(date -u +%H:%M:%S) $*"; }
fail() { echo "PAREI: $*" >&2; exit 1; }
value() { oci "$@" --raw-output 2> >(grep -v 'Query returned empty result' >&2); }
: > rede.log
trap 'tail -n 20 rede.log >&2; echo "PAREI: erro inesperado na linha $LINENO. Mande um print desta tela." >&2' ERR
# A CLI não imprime nada quando a lista vem vazia, e "null" em alguns casos.
clean() { sed 's/^null$//'; }

existing() {
  value compute instance list --compartment-id "$compartment" --all \
    --query "data[?\"display-name\"=='$NAME' && \"lifecycle-state\"!='TERMINATED' && \"lifecycle-state\"!='TERMINATING'].id | [0]" | clean
}

finish() {
  local ip=''
  say "Servidor criado. Esperando ligar."
  for _ in $(seq 30); do
    ip=$(value compute instance list-vnics --instance-id "$1" --query 'data[0]."public-ip"' 2>/dev/null | clean) || ip=''
    [ -z "$ip" ] || break
    sleep 10
  done
  echo
  echo "PRONTO. O servidor $NAME existe."
  echo "IP público: ${ip:-veja em Compute > Instances}"
  exit 0
}

[ -f "$KEY" ] || fail "Falta o arquivo $KEY. Envie-o pelo menu do Cloud Shell, em Upload."
! grep -q 'PRIVATE KEY' "$KEY" || fail "Este arquivo é a chave secreta. Apague-o daqui e envie o oracle.pub."
grep -qE '^ssh-(ed25519|rsa) ' "$KEY" || fail "O arquivo $KEY não parece uma chave pública."

say "Conferindo a conta"
domains=$(value iam availability-domain list --query 'join(`\n`, data[].name)') || fail "Não consegui consultar a conta."
compartment=$(value iam availability-domain list --query 'data[0]."compartment-id"')
[[ $compartment == ocid1.tenancy.* ]] || fail "Não identifiquei a sua conta."

id=$(existing)
[ -z "$id" ] || finish "$id"

others=$(value compute instance list --compartment-id "$compartment" --all \
  --query "length(data[?shape=='$SHAPE' && \"lifecycle-state\"!='TERMINATED'] || \`[]\`)" | clean)
[ "${others:-0}" -le $MAX_OTHERS ] || fail "Já há $others servidor(es) $SHAPE. Mais um poderia passar do limite gratuito."

used=0
for kind in boot-volume volume; do
  size=$(value bv "$kind" list --compartment-id "$compartment" --all \
    --query "sum(data[?\"lifecycle-state\"!='TERMINATED'].\"size-in-gbs\" || \`[]\`)" | clean)
  size=${size%.*}
  used=$((used + ${size:-0}))
done
[ $((used + DISK_GB)) -le $FREE_DISK_GB ] ||
  fail "Já há $used GB de disco em uso. Com mais $DISK_GB GB, passaria dos $FREE_DISK_GB GB gratuitos."

if [ $SHAPE = VM.Standard.A1.Flex ]; then
  architecture="contains(\"display-name\", 'aarch64')"
else
  architecture="!contains(\"display-name\", 'aarch64')"
  # O tipo pequeno costuma existir em um só dos domínios.
  offered=''
  for domain in $domains; do
    found=$(value compute shape list --compartment-id "$compartment" --availability-domain "$domain" --all \
      --query "length(data[?shape=='$SHAPE'] || \`[]\`)" | clean)
    [ "${found:-0}" = 0 ] || offered="$offered $domain"
  done
  domains=$offered
  [ -n "$domains" ] || fail "A sua região não oferece o servidor $SHAPE."
fi
image=$(value compute image list --compartment-id "$compartment" --all \
  --operating-system "Canonical Ubuntu" --operating-system-version 24.04 --shape $SHAPE \
  --sort-by TIMECREATED --sort-order DESC \
  --query "data[?$architecture && !contains(\"display-name\", 'Minimal')].id | [0]" | clean)
[ -n "$image" ] || fail "Não achei a imagem do Ubuntu 24.04."

say "Preparando a rede, separada das que já existem"
vcn=$(value network vcn list --compartment-id "$compartment" --all \
  --query "data[?\"display-name\"=='$NETWORK' && \"lifecycle-state\"=='AVAILABLE'].id | [0]" | clean)
if [ -z "$vcn" ]; then
  if ! vcn=$(value network vcn create --compartment-id "$compartment" --display-name $NETWORK \
    --cidr-blocks '["10.20.0.0/16"]' --dns-label affiliateflow --wait-for-state AVAILABLE --query data.id 2>rede.log); then
    tail -n 20 rede.log >&2
    echo "Redes que já existem:" >&2
    value network vcn list --compartment-id "$compartment" --all --query 'join(`\n`, data[]."display-name")' >&2
    fail "Não consegui criar a rede. Não apague nada: mande um print desta tela."
  fi
fi

gateway=$(value network internet-gateway list --compartment-id "$compartment" --vcn-id "$vcn" --query 'data[0].id' | clean)
[ -n "$gateway" ] || gateway=$(value network internet-gateway create --compartment-id "$compartment" --vcn-id "$vcn" \
  --is-enabled true --display-name $NETWORK --wait-for-state AVAILABLE --query data.id 2>>rede.log)

table=$(value network vcn get --vcn-id "$vcn" --query 'data."default-route-table-id"')
oci network route-table update --rt-id "$table" --force --route-rules \
  "[{\"destination\":\"0.0.0.0/0\",\"destinationType\":\"CIDR_BLOCK\",\"networkEntityId\":\"$gateway\"}]" >/dev/null

tcp() { echo "{\"source\":\"0.0.0.0/0\",\"protocol\":\"6\",\"tcpOptions\":{\"destinationPortRange\":{\"min\":$1,\"max\":$1}}}"; }
firewall=$(value network vcn get --vcn-id "$vcn" --query 'data."default-security-list-id"')
oci network security-list update --security-list-id "$firewall" --force --ingress-security-rules \
  "[$(tcp 22),$(tcp 80),$(tcp 443),{\"source\":\"0.0.0.0/0\",\"protocol\":\"1\",\"icmpOptions\":{\"type\":3,\"code\":4}}]" >/dev/null

subnet=$(value network subnet list --compartment-id "$compartment" --vcn-id "$vcn" --query 'data[0].id' | clean)
[ -n "$subnet" ] || subnet=$(value network subnet create --compartment-id "$compartment" --vcn-id "$vcn" \
  --cidr-block 10.20.0.0/24 --display-name $NETWORK --dns-label site --wait-for-state AVAILABLE --query data.id 2>>rede.log)

say "Procurando vaga. Deixe esta aba aberta. Para desistir, aperte Ctrl+C."
end=$((SECONDS + HOURS * 3600))
while [ $SECONDS -lt $end ]; do
  for cpus in $SIZES; do
    flexible=()
    [ $SHAPE != VM.Standard.A1.Flex ] || flexible=(--shape-config "{\"ocpus\":$cpus,\"memoryInGBs\":6}")
    for domain in $domains; do
      # Uma resposta perdida pode ter criado o servidor: confere antes de pedir outro.
      id=$(existing 2>/dev/null) || { say "A Oracle não respondeu. Tento de novo já já."; sleep $BETWEEN_TRIES; continue; }
      [ -z "$id" ] || finish "$id"
      if id=$(value compute instance launch --no-retry --compartment-id "$compartment" --availability-domain "$domain" \
        --display-name $NAME --shape $SHAPE "${flexible[@]}" \
        --image-id "$image" --boot-volume-size-in-gbs $DISK_GB --subnet-id "$subnet" --assign-public-ip true \
        --ssh-authorized-keys-file $KEY --instance-options '{"areLegacyImdsEndpointsDisabled":true}' \
        --query data.id 2>tentativa.log); then
        finish "$id"
      fi
      if grep -qiE 'out of (host )?capacity' tentativa.log; then
        say "Sem vaga: ${domain##*:}, $cpus OCPU"
      elif grep -qiE 'TooManyRequests|"status": (429|5[0-9][0-9])|timed? ?out|connection' tentativa.log; then
        say "A Oracle pediu para esperar ou não respondeu."
      else
        cat tentativa.log >&2
        fail "Erro diferente de falta de vaga. Mande um print desta tela."
      fi
      sleep $BETWEEN_TRIES
    done
  done
  say "Nova rodada em $((BETWEEN_ROUNDS / 60)) minutos."
  sleep $BETWEEN_ROUNDS
done
fail "Sem vaga depois de $HOURS horas. Rode de novo quando quiser: nada fica duplicado."
