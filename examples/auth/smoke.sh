#!/bin/sh
# Live check: default-deny 401 (problem+json + Bearer challenge), public route, HEAD, unknown path,
# 403 role check, 200 caller identity, and no token in any response or log line.
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
pid=
trap '[ -z "$pid" ] || kill "$pid" 2>/dev/null || :; rm -rf "$dir"' EXIT
blood build auth.main --dev -o "$dir/auth"
export PORT="${PORT:-8080}" MEMBER_TOKEN="member-$$-token" ADMIN_TOKEN="admin-$$-token"
"$dir/auth" 2> "$dir/log" & pid=$!
check() { # method path status [token]
    if [ "$1" = HEAD ]; then
        status=$(curl -sS --retry 5 --retry-connrefused -I -D "$dir/head" -o "$dir/body" -w '%{http_code}' \
            ${4:+-H "Authorization: Bearer $4"} "http://127.0.0.1:$PORT$2")
    else
        status=$(curl -sS --retry 5 --retry-connrefused -X "$1" -D "$dir/head" -o "$dir/body" -w '%{http_code}' \
            ${4:+-H "Authorization: Bearer $4"} "http://127.0.0.1:$PORT$2")
    fi
    kill -0 "$pid"
    cat "$dir/head" "$dir/body" >> "$dir/answers"
    echo "$1 $2 $status"
    [ "$status" = "$3" ]
}
check GET /health 200
check HEAD /health 200
check GET /me 401
grep -qi '^WWW-Authenticate: Bearer' "$dir/head"
grep -qi '^Content-Type: application/problem+json' "$dir/head"
check HEAD /me 401
check GET /unknown 401
check GET /unknown 404 "$MEMBER_TOKEN"
check GET /me 401 wrong
check GET /me 200 "$MEMBER_TOKEN"
grep -q '"name":"ada"' "$dir/body"
check GET /admin/report 403 "$MEMBER_TOKEN"
check GET /admin/report 200 "$ADMIN_TOKEN"
kill "$pid"; wait "$pid"
grep -q '"path":"/admin/report"' "$dir/log"
! grep -q -e "$MEMBER_TOKEN" -e "$ADMIN_TOKEN" "$dir/log" "$dir/answers"
