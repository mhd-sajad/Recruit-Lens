#!/usr/bin/env bash
# Adds the two secrets Docker Compose needs to .env. Values already there are kept.
set -euo pipefail

ENV_PATH="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/.env}"
umask 077
touch "$ENV_PATH"

for name in JWT_SECRET_KEY POSTGRES_PASSWORD; do
  if grep -q "^${name}=." "$ENV_PATH"; then
    echo "$name is already set."
  else
    printf '\n%s=%s\n' "$name" "$(openssl rand -hex 32)" >> "$ENV_PATH"
    echo "$name was generated."
  fi
done
