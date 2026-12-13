#!/usr/bin/env bash
# Run on a disposable amd64 desktop test machine with Docker Compose v2 or v5 and Xvfb.
set -euo pipefail

package=$(realpath "${1:?Usage: scripts/test-debian-installer.sh PACKAGE [fresh|upgrade]}")
mode=${2:-fresh}
root=$(cd "$(dirname "$0")/.." && pwd)
scratch=$(mktemp -d)
export XDG_CONFIG_HOME="$scratch/config"
export XDG_CACHE_HOME="$scratch/cache"
unset DESKTOP_API_TOKEN PHONE_SEARCH_API_TOKEN TWEEPY_BEARER_TOKEN INSTAGRAM_ACCESS_TOKEN INSTAGRAM_BUSINESS_ACCOUNT_ID INSTAGRAM_GRAPH_API_VERSION INSTAGRAM_APP_SECRET TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN
mkdir -p "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"

app_pid=
stop_whoisit() {
  if [[ -z "$app_pid" ]]; then return; fi
  kill -- "-$app_pid" 2>/dev/null || true
  wait "$app_pid" 2>/dev/null || true
  # The launcher may exit before Electron's child processes have stopped.
  for attempt in {1..30}; do
    if ! kill -0 -- "-$app_pid" 2>/dev/null; then break; fi
    sleep 0.1
  done
  kill -KILL -- "-$app_pid" 2>/dev/null || true
  app_pid=
}

cleanup() {
  stop_whoisit
  rm -rf -- "$scratch"
}
trap cleanup EXIT

base=http://127.0.0.1
settings="$XDG_CONFIG_HOME/whoisit/platform/.env"
assets=/usr/lib/whoisit/resources/osint-platform
compose=(docker compose --project-name platform --env-file "$settings" --file "$assets/compose.yaml")

launch_whoisit() {
  setsid xvfb-run -a whoisit --remote-debugging-port=9222 > "$scratch/whoisit.log" 2>&1 &
  app_pid=$!
  if ! node "$root/scripts/wait-for-desktop.mjs"; then
    cat "$scratch/whoisit.log"
    docker ps -a --filter label=com.docker.compose.project=platform
    return 1
  fi
}

if [[ "$mode" == upgrade ]]; then
  previous=1.2.5
  previous_package="whoisit_${previous}_amd64.deb"
  previous_release="https://github.com/osint-services/platform/releases/download/v$previous"
  curl -fsSL --retry 3 -o "$scratch/$previous_package" "$previous_release/$previous_package"
  curl -fsSL --retry 3 -o "$scratch/$previous_package.sha256" "$previous_release/$previous_package.sha256"
  (cd "$scratch" && sha256sum -c "$previous_package.sha256")
  chmod 755 "$scratch"
  sudo apt-get install -y "$scratch/$previous_package"
  test "$(dpkg-query -W -f='${Version}' whoisit)" = "$previous"
  install -d -m 700 "$(dirname "$settings")"
  printf 'CERTIFICATE_INVENTORY_DOMAINS=example.test\n' > "$scratch/previous.env"
  install -m 600 "$scratch/previous.env" "$settings"
  launch_whoisit
  export DESKTOP_API_TOKEN
  DESKTOP_API_TOKEN=$(sed -n 's/^DESKTOP_API_TOKEN=//p' "$settings")
  (cd "$root" && python3 scripts/test_social_mapping_e2e.py "$base")
  curl --header @- -fsS "$base/datasets" > "$scratch/previous-datasets.json" \
    <<< "Authorization: Bearer $DESKTOP_API_TOKEN"
  "${compose[@]}" exec -T social_mapping sh -c 'printf retained > /data/installer-smoke'
  stop_whoisit
elif [[ "$mode" != fresh ]]; then
  echo "Expected fresh or upgrade." >&2
  exit 2
fi

version=$(dpkg-deb --field "$package" Version)
if docker image inspect "osint-services/dataset_service:$version" >/dev/null 2>&1; then
  echo "Candidate images are already loaded. Use a clean daemon for this test." >&2
  exit 1
fi
sudo apt-get install -y "$package"
test "$(dpkg-query -W -f='${Version}' whoisit)" = "$version"

# Observe the packaged client's TLS group without changing the release's group policy.
python3 - "$assets/nginx.conf" "$scratch/nginx.conf" <<'PYTHON'
from pathlib import Path
import sys

source, target = map(Path, sys.argv[1:])
logging = '''http {
    log_format installer_handshake "installer_tls protocol=$ssl_protocol group=$ssl_curve status=$status path=$uri";
    access_log /dev/stdout installer_handshake;'''
target.write_text(source.read_text().replace("http {", logging, 1))
PYTHON
sudo install -m 644 "$scratch/nginx.conf" "$assets/nginx.conf"
launch_whoisit
"${compose[@]}" logs --no-color proxy > "$scratch/proxy.log"
grep -F 'installer_tls protocol=TLSv1.3 group=X25519MLKEM768 status=200 path=/datasets/schema/entity' \
  "$scratch/proxy.log"

test "$("${compose[@]}" port proxy 80)" = '127.0.0.1:80'
test "$(stat -c %a "$settings")" = 600
docker image inspect "osint-services/dataset_service:$version" >/dev/null

for service in dataset_service phone_search profile_checker profile_search social_mapping; do
  "${compose[@]}" exec -T "$service" sh -eu -c '
    dpkg --compare-versions "$(dpkg-query -W -f="\${Version}" libzstd1)" ge 1.5.7+dfsg-1+deb13u1
    for package in libssl3t64 openssl openssl-provider-legacy; do
      dpkg --compare-versions "$(dpkg-query -W -f="\${Version}" "$package")" ge 3.5.10-1~deb13u1
    done
    for package in libc-bin libc6; do
      dpkg --compare-versions "$(dpkg-query -W -f="\${Version}" "$package")" ge 2.41-12+deb13u6
    done
    for package in login.defs passwd; do
      dpkg --compare-versions "$(dpkg-query -W -f="\${Version}" "$package")" ge 1:4.17.4-2+deb13u1
    done
    python -c "from importlib.util import find_spec; assert find_spec(\"pip\") is None"
  '
done
"${compose[@]}" exec -T proxy sh -eu -c '
  installed=$(apk --no-network info -v)
  check_version() {
    version=$(printf "%s\n" "$installed" | awk -v prefix="$1-" "\$0 ~ \"^\" prefix \"[0-9]\" {print substr(\$0, length(prefix)+1)}")
    test -n "$version"
    test "$(apk version -t "$version" "$2")" != "<"
  }
  for package in busybox busybox-binsh ssl_client; do
    check_version "$package" 1.37.0-r32
  done
  for package in libcrypto3 libssl3 openssl; do
    check_version "$package" 3.5.10-r0
  done
  check_version libexpat 2.11.0-r0
  check_version libxml2 2.13.9-r5
  check_version zlib 1.4-r0
'
export DESKTOP_API_TOKEN
DESKTOP_API_TOKEN=$(sed -n 's/^DESKTOP_API_TOKEN=//p' "$settings")
(cd "$root" && python3 scripts/test_gateway_access.py)
desktop_curl() {
  curl --header @- "$@" <<< "Authorization: Bearer $DESKTOP_API_TOKEN"
}
test "$(desktop_curl -sS -o "$scratch/phone-response.json" -w '%{http_code}' \
  "$base/phone_search?phone_number=%2B12025550101")" = 503
python3 -c 'import json, sys; assert json.load(sys.stdin)["detail"] == "Twilio Lookup is not configured."' \
  < "$scratch/phone-response.json"

test "$(desktop_curl -sS -G -o "$scratch/map-response.json" -w '%{http_code}' \
  --data-urlencode 'place=London' --data-urlencode 'sources=unsupported' "$base/map/search")" = 422
python3 -c 'import json, sys; assert json.load(sys.stdin)["detail"] == "unsupported sources: unsupported"' \
  < "$scratch/map-response.json"

if [[ "$mode" == upgrade ]]; then
  grep -Fxf "$scratch/previous.env" "$settings" | cmp "$scratch/previous.env" -
  desktop_curl -fsS "$base/datasets" | cmp "$scratch/previous-datasets.json" -
  test "$("${compose[@]}" exec -T social_mapping cat /data/installer-smoke)" = retained
  # Every candidate tag exists, but one points to an unrelated image.
  stop_whoisit
  proxy="osint-services/proxy:$version"
  expected_proxy=$(docker image inspect --format '{{.Id}}' "$proxy")
  docker tag "osint-services/dataset_service:$version" "$proxy"
  launch_whoisit
  test "$(docker image inspect --format '{{.Id}}' "$proxy")" = "$expected_proxy"
  desktop_curl -fsS "$base/datasets" | cmp "$scratch/previous-datasets.json" -
  desktop_curl -fsS "$base/datasets/certificate-inventory" | python3 -c \
    'import json, sys; assert json.load(sys.stdin)["domains"] == ["example.test"]'
else
  (cd "$root" && python3 scripts/test_social_mapping_e2e.py "$base")
  PYTHONPATH="$root/scripts" python3 - "$base" <<'PYTHON'
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request
from desktop_http import desktop_open as urlopen

base = sys.argv[1]
body = json.dumps({
    "name": "Large synthetic import",
    "record_type": "entity",
    "rows": [{"username": f"synthetic_{i}", "bio": "sample " * 300} for i in range(600)],
}).encode()
assert 1024 * 1024 < len(body) < 16 * 1024 * 1024
with urlopen(Request(
    f"{base}/datasets/import", data=body, headers={"Content-Type": "application/json"}
), timeout=20) as response:
    assert response.status == 201
    assert json.load(response)["imported"] == 600

# An invalid radius prevents calls to external providers while testing query forwarding.
try:
    urlopen(f"{base}/search/tweets?city=London&distance=-1", timeout=10)
except HTTPError as error:
    assert error.code == 422
    assert [item["loc"] for item in json.load(error)["detail"]] == [["query", "distance"]]
else:
    raise AssertionError("The legacy map route accepted an invalid distance.")
PYTHON
fi

echo "Verified $mode installation of Whoisit $version and the loopback gateway."
