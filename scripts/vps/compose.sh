#!/usr/bin/env bash
# Atalho do docker compose de produção. Ex.: compose.sh ps | compose.sh logs -f api
source "$(dirname "$0")/comum.sh"
require_env
compose "$@"
