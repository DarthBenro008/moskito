#!/bin/sh
# Live check over real sockets: create, restart, read back. Uses SQLite, or PostgreSQL when
# DATABASE_URL names an empty database. Pass a prebuilt binary to skip the build.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin=${1:-}
dir=$(mktemp -d)
pid=
trap 'kill $pid 2>/dev/null || true; rm -rf "$dir"' EXIT
[ -n "$bin" ] || { bin=$dir/posts; (cd "$here" && blood build posts.main -o "$bin"); }
cd "$dir"
base=http://127.0.0.1:8080
start() { "$bin" & pid=$!; curl -s --retry 20 --retry-delay 1 --retry-connrefused -o /dev/null "$base/"; kill -0 "$pid"; }
expect() { # status, body text, curl arguments
    want=$1 text=$2; shift 2
    got=$(curl -sS -w '\n%{http_code}' "$@")
    echo "$got" | tr '\n' ' '; echo
    [ "${got##*
}" = "$want" ] && case $got in *"$text"*) ;; *) false ;; esac
}
# It refuses to serve an outdated database, and says what to run.
if "$bin" 2> "$dir/err"; then exit 1; fi
grep 'Pending migrations: 1 create_posts.*db migrate' "$dir/err"
"$bin" db plan
"$bin" db migrate
[ -z "$(find . -name "*.scratch")" ]
if PORT=high "$bin" 2> "$dir/err"; then exit 1; fi
grep PORT "$dir/err"
start
expect 201 '"id":1' -d '{"title":"First","body":"Hello","published":true}' "$base/posts"
expect 409 Conflict -d '{"title":"First","body":"Again","published":true}' "$base/posts"
# Twenty clients want one title at the same time: one wins, the rest get 409, and none get a 500.
race=$(seq 20 | xargs -P 20 -I{} curl -s -o /dev/null -w '%{http_code}\n' -d '{"title":"Race","body":"{}","published":true}' "$base/posts" | sort | uniq -c | tr -s ' \n' ' ')
echo "race:$race"; [ "$race" = " 1 201 19 409 " ]
kill "$pid"; wait "$pid" # a clean shutdown exits 0
start
expect 200 '"title":"First"' "$base/posts/1"
expect 400 '"field":"id"' "$base/posts/abc"
expect 404 'Not Found' "$base/posts/999"
expect 422 '' -d '{"title":1}' "$base/posts"
