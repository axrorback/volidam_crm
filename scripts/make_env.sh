#!/usr/bin/env bash
# Create .env from .env.example and generate every "change-me" secret.
# Never touches an existing .env.
set -euo pipefail
cd "$(dirname "$0")/.."
[ ! -e .env ] || { echo ".env already exists, nothing was changed." >&2; exit 1; }

umask 077
while IFS= read -r line; do
  case "$line" in
    [A-Z]*=change-me*) echo "${line%%=*}=$(openssl rand -hex 32)" ;;
    *) echo "$line" ;;
  esac
done < .env.example > .env

echo ".env is ready. Fill these in by hand:"
echo "  ACME_EMAIL, CUSTOMER_BOT_TOKEN, COURIER_BOT_TOKEN, KAFKA_BOOTSTRAP_SERVERS,"
echo "  ESKIZ_EMAIL, ESKIZ_PASSWORD, CLICK_API_CREATE_URL, CLICK_RETURN_URL, GEOCODER_USER_AGENT (contact e-mail)"
