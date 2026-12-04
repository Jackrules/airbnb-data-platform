#!/bin/bash
# Run a command with the database settings (and the Claude API key, if one is stored) taken from
# AWS Secrets Manager at start-up. Secrets live only in that process's environment, never in a file.
#   deploy/with_db_secret.sh <command> [args...]
set -euo pipefail
source /etc/airbnb.env
export AWS_DEFAULT_REGION

secret=$(aws secretsmanager get-secret-value --secret-id "$DB_SECRET_ARN" --query SecretString --output text)
export MYSQL_HOST="$DB_HOST" MYSQL_PORT=3306 MYSQL_DW_DB=airbnb_dw
MYSQL_USER=$(jq -r .username <<<"$secret")
MYSQL_PASSWORD=$(jq -r .password <<<"$secret")
export MYSQL_USER MYSQL_PASSWORD

# Optional: a secret named airbnb-platform/anthropic-api-key, stored as plain text or as
# key/value (any key name). Without it the chatbot shows retrieved reviews only.
key=$(aws secretsmanager get-secret-value --secret-id airbnb-platform/anthropic-api-key \
      --query SecretString --output text 2>/dev/null || true)
if [[ "$key" == \{* ]]; then
  key=$(jq -r 'if has("ANTHROPIC_API_KEY") then .ANTHROPIC_API_KEY else to_entries[0].value end' <<<"$key")
fi
if [ -n "$key" ]; then export ANTHROPIC_API_KEY="$key"; fi

cd /opt/airbnb
exec "$@"
