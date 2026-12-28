#!/bin/sh
# Live check: 200, 401 with a challenge and 403, and no token in any response or log line.
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
pid=
trap '[ -z "$pid" ] || kill "$pid" 2>/dev/null || :; rm -rf "$dir"' EXIT
blood build auth.main --dev -o "$dir/auth"
export PORT="${PORT:-8080}" MEMBER_TOKEN="member-$$-token" ADMIN_TOKEN="admin-$$-token"
"$dir/auth" 2> "$dir/log" & pid=$!
check() { # path status [token]
    status=$(curl -sS --retry 5 --retry-connrefused -D "$dir/head" -o "$dir/body" -w '%{http_code}' \
        ${3:+-H "Authorization: Bearer $3"} "http://127.0.0.1:$PORT$1")
    kill -0 "$pid"
    cat "$dir/head" "$dir/body" >> "$dir/answers"
    echo "$1 $status"
    [ "$status" = "$2" ]
}
check /health 200
check /me 401
grep -qi '^WWW-Authenticate: Bearer' "$dir/head"
check /me 401 wrong
check /me 200 "$MEMBER_TOKEN"
check /admin/report 403 "$MEMBER_TOKEN"
check /admin/report 200 "$ADMIN_TOKEN"
kill "$pid"; wait "$pid"
grep -q '"path":"/admin/report"' "$dir/log"
! grep -q -e "$MEMBER_TOKEN" -e "$ADMIN_TOKEN" "$dir/log" "$dir/answers"
