#!/usr/bin/env bash
# Atualiza para a versão mais nova do ramo main, ou para a versão indicada.
# Uso: atualizar.sh [commit ou tag]
# Faz backup antes. Se algo falhar, mostra como voltar.
source "$(dirname "$0")/comum.sh"
# O código baixado precisa ser legível pelos usuários sem privilégio dos containers.
umask 022

rollback_steps() {
  echo "  git checkout $previous"
  echo "  scripts/vps/compose.sh build"
  echo "  scripts/vps/restaurar.sh $backup"
}
# shellcheck disable=SC2329  # chamada pelo trap
explain_rollback() {
  echo "A ATUALIZAÇÃO FALHOU. Para voltar à versão e aos dados de antes:" >&2
  rollback_steps >&2
}

# O bash lê o script aos poucos e o git pode trocá-lo no meio: por isso tudo fica em uma função.
main() {
  require_env
  lock
  [ -z "$(git status --porcelain --untracked-files=no)" ] ||
    fail "Há arquivos alterados na VPS. Resolva antes de atualizar."
  previous=$(git rev-parse HEAD)
  git fetch --quiet --tags origin
  local wanted=${1:-origin/main} target
  target=$(git rev-parse --verify --quiet "$wanted^{commit}") || fail "Versão não encontrada: $wanted"
  if [ "$previous" = "$target" ]; then
    info "Já está nesta versão."
    return
  fi

  scripts/vps/backup.sh
  backup=$(find "$(setting BACKUP_DIR /var/backups/affiliate-flow)" -maxdepth 1 \
    -name 'affiliate-flow-*.tar.gpg' | sort | tail -n 1)
  trap explain_rollback ERR

  if [ -n "${1:-}" ]; then
    git checkout --quiet "$target"
  else
    # Depois de uma volta atrás, a VPS fica fora do ramo.
    git checkout --quiet main
    git merge --quiet --ff-only "$target"
  fi
  info "Construindo a versão $(git rev-parse --short HEAD)"
  compose build --pull
  info "Trocando os containers"
  # Arquivos de configuração montados não recriam o Nginx sozinhos.
  compose up -d --wait --remove-orphans
  compose up -d --wait --force-recreate --no-deps nginx
  # Um subprocesso: usa o verificar.sh da versão nova.
  if ! scripts/vps/verificar.sh; then
    echo "A versão nova está no ar, mas há itens com [FALHA] acima. Se o site não funcionar, volte atrás:" >&2
    rollback_steps >&2
    exit 1
  fi
  docker image prune -f >/dev/null
  info "Atualizado de ${previous:0:7} para $(git rev-parse --short HEAD)."
}
main "$@"
exit
