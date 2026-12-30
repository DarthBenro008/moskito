#!/bin/sh
# Uses each everyday command on generated apps. Pass one part to run only that: use, moved, check,
# review, dev or drivers (which needs no PostgreSQL). Needs python3 and git.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$(mktemp -d)
dev=
trap '[ -z "$dev" ] || kill "$dev" || :; [ -z "$dev" ] || wait "$dev" || :; pkill -KILL -f "$dir/cache" || :; rm -rf "$dir"' EXIT
cli=$dir/moskito
(cd "$root" && blood build moskito.cli.main --dev -o "$cli")
export MOSKITO_CACHE="$dir/cache" PORT="${MOSKITO_SMOKE_PORT:-18761}"
base=http://127.0.0.1:$PORT
unset DATABASE_URL TEST_DATABASE_URL
cd "$dir"
fail() { echo "FAILED: $*"; cat "$dir/out" "$dir/err" "$dir/log" 2>/dev/null || :; exit 1; }
# `run <status> args..` runs the CLI, keeps its output and checks the exit status.
run() {
    want=$1; shift
    rc=0; "$cli" "$@" > "$dir/out" 2> "$dir/err" || rc=$?
    [ "$rc" = "$want" ] || fail "moskito $*: exit $rc, wanted $want"
}
has() { grep -qF -- "$1" "$dir/out" || fail "missing: $1"; }
said() { grep -qF -- "$1" "$dir/err" || fail "missing on stderr: $1"; }
hidden() { ! cat "$dir/out" "$dir/err" | grep -F -- "$1" || fail "printed: $1"; }
# stdout must hold one JSON object and nothing else.
json() { python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); $1" "$dir/out" || fail "json: $1"; }
# `within <tenths of a second> command..` repeats a check until it holds.
within() { n=$1; shift; until "$@"; do n=$((n - 1)); [ "$n" -gt 0 ] || fail "never held: $*"; sleep 0.1; done; }
nothing_left() { within 20 sh -c '! pgrep -f "$1/cache/inspect/[0-9]*[.]bin" > /dev/null' - "$dir"; }
answers() { [ "$(curl -s -m 2 "$base/")" = "$1" ]; }
logged() { grep -qF -- "$1" "$dir/log"; }
reloaded() { [ "$(grep -c 'ready in' "$dir/log")" -ge "$1" ]; }
gone() { ! kill -0 "$1" 2>/dev/null; }
health() { sed -i "s|fn health() -> str { .* }|fn health() -> str { $1 }|" app/main.blood; }
start_dev() { "$cli" dev > "$dir/log" 2>&1 & dev=$!; }
part() { [ "${only:-$1}" = "$1" ]; }
only=${1:-}

if part use; then
"$cli" new blog --moskito "$root" > /dev/null
cd blog
"$cli" generate resource posts title:string published:bool > /dev/null
for bad in 'routes x' explain 'call GET' 'call GET nopath' 'call GET / --header s3cret' 'doctor x'; do
    # shellcheck disable=SC2086
    run 2 $bad --json; json 'assert d["code"] == "usage"'; hidden s3cret
done

# A server refuses to start before its migrations. `call` says so and leaves nothing behind.
run 1 call GET /posts --json
json 'assert d["code"] == "not_started" and "1 create_posts" in d["message"]'
nothing_left
run 1 doctor --json
json 'i = {x["name"]: x for x in d["data"]}
assert [n for n in i if not i[n]["ok"]] == ["database"] and "create_posts" in i["database"]["message"], i
assert list(i) == ["blood", "clang", "project", "dependencies", "settings", "database", "port"]'

run 0 db plan --json; json 'assert d["schema_version"] == 1 and d["data"]["pending"][0]["name"] == "create_posts"'
run 2 db nonsense; said 'Use db schema'
run 0 db migrate; has 'Applied 1.'
run 0 doctor; has 'ok    database: reachable, nothing pending'; has "$PORT is free"

run 0 call post /posts --body '{"title":"a b","published":true}' --json
json 'r = d["data"]
assert r["status"] == 201 and r["body"] == {"id": 1, "title": "a b", "published": True} and isinstance(r["duration_ms"], int)
assert r["headers"]["content-type"] == "application/json"'
run 0 call GET /posts/1 --header 'X-Request-Id: 01a2bb53-d75a-7e2c-8403-5128d4d7d1e2'
has '200 OK'; has '"title":"a b"'
run 1 call GET /posts/9 --json; json 'assert d["code"] == "http_error" and d["data"]["status"] == 404'

# Several requests, on the app's data, on an empty database and on a copy that a migration changes.
data=$(cksum blog.db)
run 0 call --fresh 'POST /posts {"title":"x y","published":true}' 'GET /posts/1' 'GET /posts/2' --json
json 'assert [r["status"] for r in d["data"]] == [201, 200, 404] and d["data"][1]["body"]["title"] == "x y"'
"$cli" generate field posts stars:int:1..5 --default 3 > /dev/null
run 0 call --copy 'GET /posts' 'POST /posts {"title":"c","published":true,"stars":6}' 'DELETE /posts/1'
has '200 [{"id":1,"title":"a b","published":true,"stars":3}]'; has '  422 '; has '  204'
[ "$data" = "$(cksum blog.db)" ] || fail 'the database changed'
run 1 call GET /posts; said 'add_posts_stars'
[ -z "$(find "$dir/cache" -name '*.db*' -o -name '*.log')" ] || fail 'call left files'
run 0 db migrate
run 0 call 'PUT /posts/1 {"title":"a b","published":true,"stars":4}' 'GET /posts?after=0'; has '"stars":4}]'
run 2 call --fresh --copy 'GET /posts'
nothing_left
nothing_left

# Each broken part of an installation gets its own line with a fix.
mkdir "$dir/bin" "$dir/home"
ln -s "$(command -v blood)" "$dir/bin/blood"
run_path() { rc=0; env PATH="$dir/bin" "$cli" doctor > "$dir/out" 2> "$dir/err" || rc=$?; [ "$rc" = 1 ] || fail "doctor: $rc"; }
run_path; has 'FAIL  clang: Install clang'; has 'ok    blood'
rm "$dir/bin/blood"; run_path; has 'FAIL  blood: Install it'
cp package.lock "$dir/lock"; sed -i 's|refs/tags/v0[.0-9]*|refs/tags/v0.0.1|' package.lock
run 1 doctor; has 'FAIL  blood: package.lock needs 0.0.1'; has 'blood toolchain install 0.0.1'
cp "$dir/lock" package.lock
blood=$(command -v blood); printf '#!/bin/sh\n[ "$1" = pkg ] && { echo no mirror; exit 1; }\nexec "%s" "$@"\n' "$blood" > "$dir/bin/blood"; chmod +x "$dir/bin/blood"
rc=0; PATH="$dir/bin:$PATH" "$cli" doctor > "$dir/out" 2> "$dir/err" || rc=$?; [ "$rc" = 1 ]; has 'FAIL  dependencies: Run blood pkg fetch.'
rc=0; PORT=s3cret "$cli" doctor > "$dir/out" 2> "$dir/err" || rc=$?; [ "$rc" = 1 ]
has 'FAIL  settings:'; has 'FAIL  port: PORT is not a port'; hidden s3cret
python3 -I -c "import socket,time; s=socket.create_server(('127.0.0.1',$PORT)); time.sleep(60)" & holder=$!
within 50 python3 -I -c "import socket; socket.create_connection(('127.0.0.1',$PORT)).close()" 2>/dev/null
run 1 doctor; has "FAIL  port: Port $PORT is in use"
kill "$holder"; wait "$holder" || :
(cd "$dir" && run 1 doctor && has 'FAIL  project: Run inside a Blood project')

run 0 call --help; has 'moskito review <change.patch>'
run 0 test --json; json 'assert d["data"]["passed"] == 2 and d["message"] == "Tests passed."'
run 0 test -k health; has 'passed=1'
run 2 test -k nosuchtest
sed -i 's|path == "/"$|path == "/x"|' app/main.blood
run 1 test --json; json 'assert d["code"] == "failed" and d["data"]["failed"] == 1 and d["message"].startswith("Tests failed.")'
sed -i 's|path == "/x"$|path == "/"|' app/main.blood
health 7
run 1 db plan --json; json 'assert d["code"] == "not_started" and "main.blood" in d["message"]'
run 1 call GET / --json; json 'assert d["code"] == "compile" and "main.blood" in d["message"]'
nothing_left
cd "$dir"
fi

if part moved; then
"$cli" new moved --moskito "$root" > /dev/null
cd moved
mv app service
sed 's/"app"/"service"/' workspace.blood > "$dir/workspace"; cp "$dir/workspace" workspace.blood
"$cli" generate resource posts title:string > /dev/null
[ -f service/posts.blood ] && [ ! -e app ] || fail 'the resource is not in service/'
# A database of the user's own, where an older version kept its scratch data.
python3 -I -c "import sqlite3; d=sqlite3.connect('moved.db.scratch'); d.execute('CREATE TABLE sentinel(id INTEGER PRIMARY KEY)'); d.commit(); d.close()"
kept=$(cksum moved.db.scratch)
run 0 db plan; has '1 create_posts'; ! grep -q 'could not be checked' "$dir/out" || fail 'no check for manual changes'
run 0 db migrate; run 0 db diff
[ "$kept" = "$(cksum moved.db.scratch)" ] || fail 'a database next to the live one changed'
[ "$(echo moved.db*scratch*)" = moved.db.scratch ] || fail 'db left files'
run 0 check
run 0 call 'POST /posts {"title":"a"}' 'GET /posts/1'; has '  201 '
run 0 call --fresh 'GET /posts/1'; has '  404'
[ -z "$(find "$dir/cache" -name '*.db*' -o -name '*.log')" ] || fail 'call left files'
run 0 routes; has '/posts/{id}'
run 0 explain posts.create; has 'service/posts.blood:'
run 0 openapi; has '/posts/{id}'
run 0 doctor; has 'ok    database'
run 0 upgrade --moskito "$root"; has 'Up to date.'
git init -q; git add -A; git -c user.name=t -c user.email=t@example.test commit -qm start
"$cli" generate field posts stars:int? > /dev/null
git diff > "$dir/stars.patch"; git checkout -q .
run 0 review "$dir/stars.patch"; has 'add column posts.stars'
cd "$dir"
fi

if part check; then
"$cli" new api --moskito "$root" > /dev/null
cd api
"$cli" generate resource posts title:string > /dev/null
run 0 routes; has '/posts/{id}'
run 0 explain posts.create; has 'title: str'
run 1 explain nope
run 0 check; has 'ok    blood check'; has 'ok    blood lint'; ! grep -q 'api diff' "$dir/out" || fail 'api diff without openapi.json'
"$cli" openapi > openapi.json
sed -i 's|status: 201)|status: 200)|' app/posts.blood
run 1 check --json
json 'i = {x["name"]: x for x in d["data"]}
assert [n for n in i if not i[n]["ok"]] == ["api diff"] and "BREAKING" in i["api diff"]["message"], i'
health 7
# Each step still runs and reports after another failed.
run 1 check --json
json 'assert [x["name"] for x in d["data"] if not x["ok"]] == ["blood check", "blood lint", "api diff"] and "main.blood" in d["data"][0]["message"]'
cd "$dir"
fi

if part review; then
"$cli" new shop --moskito "$root" > /dev/null
cd shop
"$cli" generate resource items name:string price:int > /dev/null
echo "NOTE='s3cret'" > .env
run 0 db migrate
run 0 call POST /items --body '{"name":"a","price":1}'
git init -q; git add -A; git -c user.name=t -c user.email=t@example.test commit -qm start
"$cli" generate field items stock:int > /dev/null
git diff > "$dir/add.patch"
sed -i 's|        // moskito:migrations|        sql.Migration { version: 3, name: "drop_price", up: "ALTER TABLE \\"items\\" DROP COLUMN \\"price\\";" },\n&|' app/main.blood
sed -i '/CREATE TABLE/!{s/, price: i64//; s/, price: r.price//; s/, \\"price\\" = ${input.price}//; s/, \\"price\\"//g; s/, ${input.price}//}' app/items.blood
echo '# x' >> .gitignore
git diff > "$dir/drop.patch"
git checkout -q .
before=$(find . -type f ! -path './.git/*' -exec cksum {} + | sort)
run 1 review "$dir/add.patch"
has 'BREAKING  POST /items  body.stock required field added'; has 'ok        GET /items  200 response[].stock field added'
has 'Risk: safe'; has 'add column items.stock'; said 'Clients break. Nothing was changed.'; hidden s3cret
rc=0; "$cli" review - --json < "$dir/drop.patch" > "$dir/out" 2> "$dir/err" || rc=$?; [ "$rc" = 1 ] || fail "review -: $rc"
json 'assert d["code"] == "breaking" and d["data"]["database"]["data"]["risk"] == "destructive" and any("price" in c["at"] and c["breaking"] for c in d["data"]["api"])'
[ "$before" = "$(find . -type f ! -path './.git/*' -exec cksum {} + | sort)" ] || fail 'review changed the project'
[ -z "$(find "$dir/cache" -name '*.review' -o -name '*.db*' -o -name .env)" ] || fail 'review left files'
sed 's/drop_price/bad/; s/DROP COLUMN \\"price\\"/ADD COLUMN/' "$dir/drop.patch" > "$dir/blocked.patch"
run 1 review "$dir/blocked.patch"; said 'The migrations cannot be applied.'
echo 'not a patch' > "$dir/bad.patch"; run 1 review "$dir/bad.patch"; said 'does not apply'
run 2 review
cd "$dir"
fi

if part dev; then
"$cli" new live --moskito "$root" > /dev/null
cd live
"$cli" generate resource posts title:string > /dev/null
# A route that takes far longer than anyone waits.
python3 -I - <<'PY'
p = 'app/main.blood'
s = open(p).read()
s = s.replace('    // moskito:routes', '    @http.get(path: "/slow")\n    fn slow() -> str\n    // moskito:routes')
s = s.replace('    // moskito:services', '    std.sys.Clock,\n    // moskito:services')
s = s.replace('    // moskito:handlers', '    fn slow() -> str { std.sys.Clock.sleep(std.time.Duration { ns: 60000000000 }); "late" }\n    // moskito:handlers')
open(p, 'w').write(s)
PY
port=$PORT; unset PORT; echo "PORT=$port" > .env
start_dev
within 900 answers ok
logged 'migrations: Applied 1.' || fail 'dev did not migrate'
within 20 logged 'ready in'
run 1 dev; said 'already runs here'
run 0 call GET / --json; json 'assert d["data"]["body"] == "ok"'
[ "$(grep -c '"route":"/"' "$dir/log")" -ge 2 ] || fail 'call did not use the running server'
run 0 doctor; has "$port is served by moskito dev"
server=$(pgrep -P "$dev")

health 7
within 600 logged 'does not compile'
logged 'The last good version still runs' || fail 'no word about the old version'
answers ok || fail 'a broken edit stopped the server'
[ "$server" = "$(pgrep -P "$dev")" ] || fail 'a broken edit replaced the server'
health '"new"'
within 600 answers new
gone "$server" || fail 'the old server still runs'

# A new port in .env moves the server.
base=http://127.0.0.1:$((port + 1)); echo "PORT=$((port + 1))" > .env
within 600 answers new

# A destructive migration waits for approval, and the old version goes on.
cp app/main.blood "$dir/main.orig"
sed -i 's|        // moskito:migrations|        sql.Migration { version: 2, name: "drop_posts", up: "DROP TABLE posts;" },\n&|' app/main.blood
within 600 logged '--approve'
answers new || fail 'a refused migration stopped the server'
cp "$dir/main.orig" app/main.blood

# A server that dies is reported, and `call` does not take a stranger on its port for it.
within 600 reloaded 4
pkill -KILL -f "$dir/cache/inspect/[0-9]*[.]bin\$"
within 50 logged 'The server stopped'
timeout 60 python3 -I -m http.server --bind 127.0.0.1 "$((port + 1))" > /dev/null 2>&1 & holder=$!
within 50 curl -fs -o /dev/null "$base/"
run 0 call GET /; has new
kill "$holder"; wait "$holder" || :

# Ctrl-C ends both while a request is open.
touch app/main.blood
within 600 reloaded 5
curl -s -m 20 "$base/slow" > /dev/null & client=$!
sleep 0.5; kill -INT "$dev"
rc=0; wait "$dev" || rc=$?; dev=; wait "$client" || :
[ "$rc" = 0 ] || fail "dev exited $rc on SIGINT"
nothing_left

# SIGTERM during a build ends the compiler too.
health '"newer"'
start_dev
within 100 pgrep -f "blood build app.main --dev -o $dir/cache" > /dev/null
kill "$dev"; rc=0; wait "$dev" || rc=$?; dev=; [ "$rc" = 0 ] || fail "dev exited $rc on SIGTERM"
nothing_left
"$cli" call GET /slow > /dev/null 2>&1 & dev=$!
within 100 pgrep -f "blood build app.main --dev -o $dir/cache" > /dev/null
kill "$dev"; rc=0; wait "$dev" || rc=$?; dev=; [ "$rc" = 1 ] || fail "call exited $rc on SIGTERM while building"
nothing_left
# And during a request that does not end.
"$cli" call GET /slow > /dev/null 2>&1 & dev=$!
within 600 pgrep -f "$dir/cache/inspect/[0-9]*[.]bin$" > /dev/null
sleep 0.5; kill "$dev"; rc=0; wait "$dev" || rc=$?; dev=; [ "$rc" = 1 ] || fail "call exited $rc on SIGTERM"
nothing_left

# Another blood command can cancel a build. dev tries again without an edit.
printf '#!/bin/sh\nif [ "$1" = build ] && [ ! -e "%s" ]; then : > "%s"; echo "error: source was superseded by a newer owner"; exit 2; fi\nexec "%s" "$@"\n' \
    "$dir/once" "$dir/once" "$(command -v blood)" > "$dir/blood"
chmod +x "$dir/blood"
old=$PATH; PATH=$dir:$PATH; start_dev; PATH=$old
within 50 logged superseded
within 600 answers newer
within 20 logged 'ready in'
# A dev that was killed outright leaves its file. It counts as none.
server=$(pgrep -P "$dev"); kill -KILL "$dev"; wait "$dev" || :; dev=; kill "$server"
within 100 gone "$server"
ls "$dir"/cache/inspect/*.dev > /dev/null || fail 'expected a stale file'
run 0 call GET /; has newer
stale=$(ls "$dir"/cache/inspect/*.dev); echo "{\"pid\":$$,\"port\":$port}" > "$stale"
run 0 call GET /; has newer
nothing_left
cd "$dir"
fi

if part drivers; then
export PORT="${PORT:-${port:-18761}}"
"$cli" new pg --db postgres --moskito "$root" > /dev/null
cd pg
"$cli" generate resource posts title:string > /dev/null
export DATABASE_URL=postgres://owner:s3cret@127.0.0.1:1/shop_test
run 1 doctor --json; hidden s3cret; hidden shop_test
json 'i = {x["name"]: x for x in d["data"]}
assert [n for n in i if not i[n]["ok"]] == ["database"] and "DATABASE_URL" in i["database"]["message"], i'
run 1 call GET / --json; hidden s3cret
run 0 test; has 'passed=1'; said 'Skipped the PostgreSQL tests'
unset DATABASE_URL
run 1 doctor; has 'FAIL  settings:'; has 'database_url: missing'
nothing_left
cd "$dir"
"$cli" new plain-app --db none --moskito "$root" > /dev/null
cd plain-app
run 0 doctor; has 'ok    settings'; ! grep -q database: "$dir/out" || fail 'a database without one'
run 1 db plan; said 'no database'
nothing_left
cd "$dir"
fi
echo "commands smoke passed"
