#!/usr/bin/env bash
# Run from any directory with Compose 2.24.4+ and initialized platform submodules.
set -eu
cd "$(dirname "$0")/.."
project="phone-gateway-check-$(openssl rand -hex 8)"
export DESKTOP_API_TOKEN="$(openssl rand -hex 32)"
export PHONE_SEARCH_API_TOKEN="$(openssl rand -hex 32)"
export TWILIO_ACCOUNT_SID='' TWILIO_AUTH_TOKEN=''
export PHONE_SEARCH_LOOKUP_COST_MICRO_USD=5 PHONE_SEARCH_DAILY_BUDGET_MICRO_USD=5
export PHONE_SEARCH_REQUESTS_PER_MINUTE=10
compose=(docker compose --env-file /dev/null -p "$project" -f docker-compose.yml -f tests/phone_gateway/compose.yml)
cleanup() { "${compose[@]}" down --volumes --remove-orphans --rmi local; }
trap cleanup EXIT
"${compose[@]}" up --build -d proxy phone_search
base="http://$("${compose[@]}" port proxy 80)"
wait_ready() {
    curl --noproxy '*' --fail --silent --retry 30 --retry-delay 1 --retry-all-errors "$base/phone_search/healthz" >/dev/null
}
lookup="$base/phone_search?phone_number=%2B12025550100"
status() { curl --noproxy '*' -sS -o /dev/null -w '%{http_code}' "$@" "$lookup"; }
wait_ready
test "$(status)" = 401
test "$(status -H "Authorization: Bearer $PHONE_SEARCH_API_TOKEN")" = 401
BASE="$base" PYTHONPATH=scripts python3 - <<'PY'
import json
import os
from desktop_http import desktop_open

with desktop_open(os.environ["BASE"] + "/phone_search?phone_number=%2B12025550100") as response:
    assert response.status == 200
    assert json.load(response)["caller_name"] == "Fixture Caller"
PY
"${compose[@]}" up -d --no-deps --force-recreate phone_search
wait_ready
test "$(status -H "Authorization: Bearer $DESKTOP_API_TOKEN")" = 429
test "$("${compose[@]}" exec -T phone_search cat /data/mock-attempts)" = lookup
echo 'Phone gateway integration passed.'
