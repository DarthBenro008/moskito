#!/bin/sh
# Default SQLite. Set DATABASE_URL to a disposable PostgreSQL database ending in _test,
# or pass none to exercise a standalone HTTP project.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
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
posts() { "$cli" generate resource posts title:string body:text author:users editor:users? published:bool "$@"; }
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
    if posts; then exit 1; fi # it refers to users
    "$cli" generate resource users email:string:unique bio:text?
    before=$(cksum app/*)
    posts --dry-run --json > "$dir/result"
    grep '"dry_run":true' "$dir/result"
    [ "$before" = "$(cksum app/*)" ]
    posts
    "$cli" generate resource ratings count:int:0..10 score:float
    unchanged
    echo '// keep this edit' >> app/posts.blood
    unchanged
fi
blood check
blood lint > "$dir/lint" 2>&1 || { cat "$dir/lint"; exit 1; }
grep '^ok: 0 lint findings' "$dir/lint"
blood test
blood build app.main --dev -o "$dir/server"
if PORT=high "$dir/server" 2> "$dir/err"; then exit 1; fi
grep PORT "$dir/err"
if [ "$db" != none ]; then
    # A server never changes the schema. It says what to do instead.
    if "$dir/server" 2> "$dir/err"; then exit 1; fi
    grep 'Pending migrations: 1 create_users, 2 create_posts, 3 create_ratings' "$dir/err"
    "$dir/server" db plan
    "$dir/server" db migrate
    "$dir/server" db diff
fi
start
expect 200 ok "$base/"
if [ "$db" = none ]; then exit 0; fi
expect 201 '"bio":null' -d '{"email":"a@x.test"}' "$base/users"
author=$(sed -n 's/^{"id":\([0-9]*\),.*/\1/p' "$dir/body")
expect 409 '' -d '{"email":"a@x.test"}' "$base/users"
expect 422 '' -d '{"title":' "$base/posts"
expect 400 '"field":"id"' "$base/posts/abc"
expect 404 '' "$base/posts/0"
expect 201 '"title":"First"' -d '{"title":"First","body":"Hello","author_id":'"$author"',"published":true}' "$base/posts"
id=$(sed -n 's/^{"id":\([0-9]*\),.*/\1/p' "$dir/body")
[ -n "$id" ]
expect 409 '' -d '{"title":"No author","body":"","author_id":0,"published":true}' "$base/posts"
expect 200 'a@x.test' "$base/posts/$id/author"
expect 404 '' "$base/posts/$id/editor"
expect 409 '' -X DELETE "$base/users/$author"
expect 200 '"title":"First"' "$base/posts?author_id=$author&published=true&title=First"
expect 200 '[]' "$base/posts?author_id=$author&published=false"
expect 400 '' "$base/posts?published=maybe"
expect 200 '"title":"First"' "$base/posts"
expect 200 '"title":"First"' "$base/posts?after=$((id - 1))"
expect 200 '[]' "$base/posts?after=$id"
expect 400 '' "$base/posts?after=x"
expect 200 '"published":false' -X PUT -d '{"title":"Edited","body":"Bye","author_id":'"$author"',"published":false}' "$base/posts/$id"
stop
start
expect 200 '"title":"Edited"' "$base/posts/$id"
expect 204 '' -X DELETE "$base/posts/$id"
expect 404 '' "$base/posts/$id"
expect 404 '' -X DELETE "$base/posts/$id"
expect 404 '' -X PUT -d '{"title":"Gone","body":"Bye","author_id":'"$author"',"published":false}' "$base/posts/$id"
expect 201 '' -d '{"count":10,"score":1.5}' "$base/ratings"
expect 422 '' -d '{"count":11,"score":1.5}' "$base/ratings"
stop
# A field added later: rows that exist get the default, and its limits hold.
"$cli" generate field users level:int:1..9 --default 3
blood check
blood test
# A destructive change needs the approval of exactly what was shown.
sed -i 's|        // moskito:migrations|        sql.Migration { version: 5, name: "drop_ratings", up: "DROP TABLE ratings;" },\n&|' app/main.blood
blood build app.main --dev -o "$dir/server"
if "$dir/server" db migrate > "$dir/result" 2>&1; then exit 1; fi
hash=$(sed -n 's/.*--approve \([0-9a-f]*\).*/\1/p' "$dir/result")
if "$dir/server" db migrate --approve 0000000000000000; then exit 1; fi
"$dir/server" db migrate --approve "$hash"
start
expect 200 '"level":3' "$base/users/$author"
expect 422 '' -d '{"email":"b@x.test","level":10}' "$base/users"
expect 201 '"level":9' -d '{"email":"b@x.test","level":9}' "$base/users"
stop
echo "cli smoke passed"
