#!/bin/bash
# Lado do arquivo cifrado. Roda na imagem da API, que já traz o openssl.
# A senha chega pela entrada padrão em base64: assim acentos não dependem da
# codificação do PowerShell, e ela não aparece em argumento nem em variável do Docker.
set -euo pipefail
# Mensagens sem acentos: o PowerShell 5.1 pode trocar os caracteres.
umask 077
fail() { echo "ERRO: $*" >&2; exit 1; }
password=$(tr -cd 'A-Za-z0-9+/=' | base64 -d) || fail "Senha ilegivel."
case $password in "" | *$'\n'*) fail "Senha vazia ou invalida." ;; esac
crypt() { openssl enc -aes-256-cbc -md sha256 -pbkdf2 -iter 600000 -salt -pass fd:3 "$@" 3<<<"$password"; }

name=${2:-}
[[ $name =~ ^[A-Za-z0-9._-]+$ ]] || fail "Nome de arquivo invalido."
file=/copias/$name
cd /trabalho

# Abre o pacote em uma pasta vazia e confere cada arquivo dentro dele.
unpack() {
  mkdir "$1"
  crypt -d -in "$2" 2>/dev/null | tar -C "$1" --no-same-owner --no-same-permissions -xf - 2>/dev/null || return 1
  (cd "$1" && [ -f SHA256SUMS ] && sha256sum --quiet --strict -c SHA256SUMS >/dev/null 2>&1)
}

case ${1:-} in
  guardar)
    trap 'rm -f -- "${file:?}.parcial"; find /trabalho -mindepth 1 -delete' EXIT
    [ ! -e "$file" ] || fail "O arquivo $name ja existe."
    mkdir pacote
    mv banco.dump informacoes.txt pacote/
    # Cópia dos vídeos prontos; os que ainda estão sendo gerados (.part) ficam de fora.
    mkdir pacote/videos
    find /srv/videos -maxdepth 1 -type f ! -name '*.part' -exec cp -t pacote/videos {} +
    echo "videos=$(find pacote/videos -type f | wc -l)" >> pacote/informacoes.txt
    (cd pacote && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
    tar -C pacote -cf - . | crypt -out "$file.parcial" || fail "Nao foi possivel gravar a copia. Confira o espaco livre."
    # Relê do disco: uma cópia que não abre não conta como feita.
    unpack conferir "$file.parcial" || fail "A copia gravada nao confere."
    cmp -s pacote/SHA256SUMS conferir/SHA256SUMS || fail "A copia gravada nao confere."
    mv "$file.parcial" "$file"
    cat pacote/informacoes.txt
    ;;

  abrir)
    [ -f "$file" ] || fail "Arquivo nao encontrado: $name"
    find /trabalho -mindepth 1 -delete
    trap 'find /trabalho -mindepth 1 -delete' EXIT
    unpack pacote "$file" || fail "Nao foi possivel abrir. A senha esta errada ou o arquivo esta danificado."
    cat pacote/informacoes.txt
    if [ "${3:-}" != so-conferir ]; then
      trap - EXIT
      mv pacote/* .
      rmdir pacote
    fi
    ;;

  preparar-videos)
    # Ficam ao lado dos atuais, no mesmo volume: a troca depois é só renomear.
    rm -rf -- /srv/videos/.novo
    mkdir /srv/videos/.novo
    cp -a videos/. /srv/videos/.novo/
    chown -R --reference=/srv/videos /srv/videos/.novo
    find /srv/videos/.novo -type f -exec chmod 644 {} +
    ;;

  trocar-videos)
    cd /srv/videos
    [ -d .novo ] || fail "Os videos da copia nao foram preparados."
    rm -rf -- .anterior
    mkdir .anterior
    chown --reference=/srv/videos .anterior
    find . -maxdepth 1 -type f -exec mv -t .anterior {} +
    find .novo -maxdepth 1 -type f -exec mv -t . {} +
    rm -rf -- .novo
    find /trabalho -mindepth 1 -delete
    ;;

  *) fail "Operacao desconhecida." ;;
esac
