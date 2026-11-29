#!/bin/sh
set -eu
# Interpolate only validated bearer-token characters into nginx directives.
for token in "${DESKTOP_API_TOKEN:-}" "${PHONE_SEARCH_API_TOKEN:-}"; do
    case "$token" in
        ''|*[!a-zA-Z0-9._~-]*) echo 'Invalid gateway token configuration' >&2; exit 1 ;;
    esac
    [ "${#token}" -ge 32 ] || { echo 'Gateway tokens must have at least 32 characters' >&2; exit 1; }
done
[ "$DESKTOP_API_TOKEN" != "$PHONE_SEARCH_API_TOKEN" ] || { echo 'Use distinct gateway tokens' >&2; exit 1; }
umask 077
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
    -subj '/CN=Whoisit local gateway' -addext 'subjectAltName=IP:127.0.0.1' \
    -addext 'basicConstraints=critical,CA:FALSE' \
    -keyout /etc/nginx/desktop.key -out /etc/nginx/desktop.crt
printf 'if ($http_authorization != "Bearer %s") { return 401; }\n' "$DESKTOP_API_TOKEN" > /etc/nginx/desktop-auth.inc
printf 'proxy_set_header Authorization "Bearer %s";\n' "$PHONE_SEARCH_API_TOKEN" > /etc/nginx/phone-auth.inc
