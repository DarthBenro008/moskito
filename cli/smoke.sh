#!/bin/sh
# Default SQLite. Set DATABASE_URL to a disposable PostgreSQL database ending in _test,
# or pass none to exercise a standalone HTTP project.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
dir=$(mktemp -d)
pid=
stop() { kill "$pid"; wait "$pid"; pid=; }
trap '[ -z "$pid" ] || stop; rm -rf "$dir"' EXIT
cli=$dir/moskito
(cd "$root" && blood build moskito.cli.main --dev -o "$cli")
cd "$dir"
db=sqlite
if [ -n "${DATABASE_URL:-}" ]; then
    case "$DATABASE_URL" in */?*_test) ;; *) echo "Use a disposable database ending in _test" >&2; exit 2;; esac
    db=postgres
    export TEST_DATABASE_URL=$DATABASE_URL
fi
if [ "${1:-}" = none ]; then db=none; fi
export PORT=${MOSKITO_SMOKE_PORT:-18657}
base=http://127.0.0.1:$PORT
start() {
    "$dir/server" & pid=$!
    curl -fs --retry 10 --retry-delay 1 --retry-connrefused -o /dev/null "$base/"
    kill -0 "$pid"
}
expect() {
    want=$1 text=$2; shift 2
    got=$(curl -sS -o "$dir/body" -w '%{http_code}' "$@")
    echo "$got $(cat "$dir/body")"
    [ "$got" = "$want" ]
    case $(cat "$dir/body") in *"$text"*) ;; *) exit 1;; esac
}
posts() { "$cli" generate resource posts title:string body:text published:bool "$@"; }
unchanged() {
    before=$(cksum app/*)
    rc=0; posts --json > "$dir/result" || rc=$?
    [ "$rc" = 1 ]
    grep 'posts.blood.*posts_tests.blood' "$dir/result"
    [ "$before" = "$(cksum app/*)" ]
}
"$cli" new blog --db "$db" --moskito "$root" --json
cd blog
if [ "$db" = none ]; then
    if posts; then exit 1; fi
    if grep -q 'sql\.' package.lock; then exit 1; fi
else
    before=$(cksum app/*)
    posts --dry-run --json > "$dir/result"
    grep '"dry_run":true' "$dir/result"
    [ "$before" = "$(cksum app/*)" ]
    posts
    "$cli" generate resource ratings count:int score:float
    unchanged
    echo '// keep this edit' >> app/posts.blood
    unchanged
fi
blood check
blood lint > "$dir/lint" 2>&1 || { cat "$dir/lint"; exit 1; }
grep '^ok: 0 lint findings' "$dir/lint"
blood test
blood build app.main --dev -o "$dir/server"
start
expect 200 ok "$base/"
if [ "$db" = none ]; then exit 0; fi
expect 422 '' -d '{"title":' "$base/posts"
expect 400 '"field":"id"' "$base/posts/abc"
expect 404 '' "$base/posts/0"
expect 201 '"title":"First"' -d '{"title":"First","body":"Hello","published":true}' "$base/posts"
id=$(sed -n 's/^{"id":\([0-9]*\),.*/\1/p' "$dir/body")
[ -n "$id" ]
expect 200 '"title":"First"' "$base/posts"
expect 200 '"title":"First"' "$base/posts?after=$((id - 1))"
expect 200 '[]' "$base/posts?after=$id"
expect 400 '' "$base/posts?after=x"
expect 200 '"published":false' -X PUT -d '{"title":"Edited","body":"Bye","published":false}' "$base/posts/$id"
stop
start
expect 200 '"title":"Edited"' "$base/posts/$id"
expect 204 '' -X DELETE "$base/posts/$id"
expect 404 '' "$base/posts/$id"
expect 404 '' -X DELETE "$base/posts/$id"
expect 404 '' -X PUT -d '{"title":"Gone","body":"Bye","published":false}' "$base/posts/$id"
expect 200 '[' "$base/ratings"
stop
