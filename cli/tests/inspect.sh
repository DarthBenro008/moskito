#!/bin/sh
# Inspects scaffolded projects and compares the report with a running app. Needs python3.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$(mktemp -d)
pid=
trap '[ -z "$pid" ] || { kill "$pid"; wait "$pid" || :; }; rm -rf "$dir"' EXIT
cli=$dir/moskito
(cd "$root" && blood build moskito.cli.main --dev -o "$cli")
export MOSKITO_CACHE="$dir/cache" PORT="${MOSKITO_SMOKE_PORT:-18731}"
unset DATABASE_URL
cd "$dir"
# `run <status> args..` runs the CLI, keeps stdout in $dir/out and checks the exit status.
run() {
    want=$1; shift
    rc=0; "$cli" "$@" > "$dir/out" 2> "$dir/err" || rc=$?
    [ "$rc" = "$want" ] || { echo "moskito $*: exit $rc, wanted $want"; cat "$dir/out" "$dir/err"; exit 1; }
}
has() { grep -qF -- "$1" "$dir/out" || { echo "missing: $1"; cat "$dir/out"; exit 1; }; }
json() { python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); $1" "$dir/out"; }

"$cli" new blog --moskito "$root" > /dev/null
cmp "$root/LICENSE" blog/vendor/moskito/LICENSE
cd blog
run 0 inspect
has '/  '
"$cli" generate resource posts title:string body:text published:bool > /dev/null
"$cli" generate resource ratings label:string count:int score:float live:bool > /dev/null

# A capture in a mount path, a nested mount, and fields whose JSON differs from the Blood names.
cat > app/notes.blood <<'BLOOD'
namespace app

@derive(std.Json)
enum Color { Red, Green }

type Rank = u8 where self > 0

@derive(std.Json)
struct Note { @std.Json(rename: "noteTitle") title: str, pinned: bool = false, due: Option<str>, color: Color, rank: Rank }

@derive(Copy)
enum Refusal { Locked, Gone }
impl http.Status for Refusal { fn status(e: Self) -> u16 { match e { .Locked => 423, .Gone => 410 } } }

@derive(http.Api)
service Notes {
    @http.get(path: "/{note}")
    fn show(note: u64) -> Note fails { Refusal }
}

@derive(http.Api)
service Team {
    @http.mount(path: "/notes")
    fn notes(mut r: http.At<Notes.Http.Routes>) -> http.Response
}

@derive(http.Api)
service Orphan {
    @http.get(path: "/orphan")
    fn orphan() -> str
}

layer Notes.Live: Notes {
    fn show(note: u64) -> Note fails { Refusal } {
        if note == 0 { fail Refusal.Locked }
        Note { title: "n", pinned: false, due: .None, color: .Red, rank: 1 }
    }
}

layer Team.Live: Team needs { Notes } {
    fn notes(mut r: http.At<Notes.Http.Routes>) -> http.Response { Notes.Http.handle(mut r) }
}
BLOOD
python3 -I - <<'PY'
p = 'app/main.blood'
s = open(p).read()
s = s.replace('    // moskito:routes', '    @http.mount(path: "/teams/{team}")\n    fn teams(team: u32, mut r: http.At<Team.Http.Routes>) -> http.Response\n    // moskito:routes')
s = s.replace('    // moskito:services', '    Team,\n    // moskito:services')
s = s.replace('    // moskito:handlers', '    fn teams(team: u32, mut r: http.At<Team.Http.Routes>) -> http.Response { Team.Http.handle(mut r) }\n    // moskito:handlers')
s = s.replace('    // moskito:layers', '    Notes.Live, Team.Live,\n    // moskito:layers')
open(p, 'w').write(s)
PY
before=$(cksum app/* workspace.blood package.lock)

run 0 inspect
has 'posts.create'; has '/posts/{id}'; has '/teams/{team}/notes/{note}'; has 'team:u32 note:u64'; has 'not served: app.Orphan'
run 0 inspect --json
cp "$dir/out" "$dir/all.json"
json 'assert d["schema_version"] == 2 and d["ok"]
ids = [r["id"] for r in d["data"]["routes"]]
assert len(ids) == len(set(ids)) == 12 and "teams.notes.show" in ids, ids
r = {r["id"]: r for r in d["data"]["routes"]}
assert r["posts.create"]["input"] == "app.Posts.Input" and r["ratings.create"]["input"] == "app.Ratings.Input"
assert r["root.health"]["effects"] is None and r["posts.create"]["effects"]["evidence"] == "declared"
assert "tests" not in r["posts.create"] and d["data"]["unserved"] == ["app.Orphan"]
# Two resources with the same operations: each route keeps its own types, errors and effects.
for name, api in [("posts", "app.Posts"), ("ratings", "app.Ratings")]:
    own = [x for x in r.values() if x["id"].startswith(name + ".")]
    assert len(own) == 5
    for x in own:
        assert x["service"] == api and x["path"].split("/")[1] == name, x
        assert set(x["effects"]["reads"] + x["effects"]["writes"]) == {name}, x
        assert all(t is None or t in (api + ".Input", api + ".Output", "Vec<" + api + ".Output>") for t in (x["input"], x["output"])), x
assert {e["name"]: e["status"] for e in r["posts.get"]["errors"]} == {"app.Database.Conflict": 409, "app.Database.Unavailable": 503, "app.Database.Failed": 500, "std.NotFound": 404}
assert {e["name"]: e["status"] for e in r["teams.notes.show"]["errors"]} == {"app.Refusal.Locked": 423, "app.Refusal.Gone": 410}'
run 0 inspect posts.create
has 'title: str'; has 'published: bool'; has 'handler app.Posts.Sql app/posts.blood:'; has 'test    app.posts CRUD app/posts_tests.blood:8'
run 0 inspect ratings --json
cp "$dir/out" "$dir/ratings.json"
json 't = {t["name"]: t for t in d["data"]["types"]}
assert [(f["name"], f["type"], f["optional"]) for f in t["app.Ratings.Input"]["fields"]] == [("label","str",False),("count","i64",False),("score","f64",False),("live","bool",False)]
assert len(d["data"]["routes"]) == 5
for r in d["data"]["routes"]:
    for at, text in [(r["source"], "fn " + r["operation"]), (r["handlers"][0], "fn " + r["operation"])]:
        assert text in open(at["file"]).read().split("\n")[at["line"] - 1], at'
run 0 inspect teams --json
cp "$dir/out" "$dir/notes.json"
json 't = {t["name"]: t for t in d["data"]["types"]}
f = {f["name"]: f for f in t["app.Note"]["fields"]}
assert f["title"]["wire"] == "noteTitle" and f["pinned"]["optional"] and f["due"]["optional"] and not f["color"]["optional"]
assert t["app.Color"]["variants"] == ["Red", "Green"]
assert f["rank"]["type"] == "app.Rank" and (t["app.Rank"]["kind"], t["app.Rank"]["base"], t["app.Rank"]["rule"]) == ("refined", "u8", "self > 0")'
[ "$before" = "$(cksum app/* workspace.blood package.lock)" ]
run 0 inspect posts --json
cp "$dir/out" "$dir/posts.json"

# An unchanged project answers from the last result, byte for byte.
run 0 inspect --json
cmp "$dir/out" "$dir/all.json"

run 1 inspect post.creat --json
json 'assert d["code"] == "not_found" and "posts.create" in d["message"]'
run 2 inspect a b --json
# Broken code that no route reaches still stops inspection, and nothing old is shown.
printf 'namespace app\n\nfn broken() -> u8 { "no" }\n' > app/broken.blood
run 1 inspect --json
json 'assert d["code"] == "compile" and "app/broken.blood" in d["message"] and d["data"] is None'
rm app/broken.blood
cp app/posts.blood "$dir/posts.orig"
# Same file length: only the contents tell the cache that something changed.
sed -i 's|status: 204)|status: 202)|' app/posts.blood
run 0 inspect posts.remove
has 'DELETE /posts/{id}  202'
cp "$dir/posts.orig" app/posts.blood

# A saved API document has no changes until the code changes what clients see.
run 0 openapi
cp "$dir/out" "$dir/api.json"
json 'assert d["openapi"] == "3.1.0" and sum(len(p) for p in d["paths"].values()) == 12
s = d["components"]["schemas"]
assert s["app.Note"]["properties"]["noteTitle"] == {"type": "string"} and s["app.Color"]["enum"] == ["Red", "Green"]
assert set(d["paths"]["/teams/{team}/notes/{note}"]["get"]["responses"]) == {"200", "400", "410", "423"}'
run 0 api diff "$dir/api.json"
sed -i 's|status: 201)|status: 200)|' app/posts.blood
run 1 api diff "$dir/api.json" --json
json 'assert d["code"] == "breaking" and [c["at"] for c in d["data"] if c["breaking"]] == ["201 response"] and d["data"][0]["route"] == "POST /posts"'
cp "$dir/posts.orig" app/posts.blood
# Tests that no longer compile do not hide what a change does to clients. Anything else stops.
printf 'namespace app\n\ntest "stale" { assert gone() }\n' > app/stale_tests.blood
run 0 api diff "$dir/api.json"
grep -q 'some tests do not compile' "$dir/err"
mv app/stale_tests.blood app/stale.blood
run 1 api diff "$dir/api.json"
grep -q 'does not compile' "$dir/err"
rm app/stale.blood
run 1 api diff app/main.blood
run 2 api

# Every reported GET route answers as described.
blood build app.main --dev -o "$dir/server"
"$dir/server" db migrate
"$dir/server" & pid=$!
curl -fs --retry 10 --retry-delay 1 --retry-connrefused -o /dev/null "http://127.0.0.1:$PORT/"
python3 -I - "$dir" <<'PY'
import json, os, re, sys, urllib.request, urllib.error
dir, base = sys.argv[1], "http://127.0.0.1:" + os.environ["PORT"]
def call(method, path, body=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, body and json.dumps(body).encode(), method=method), timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
docs = [json.load(open(f"{dir}/{n}.json"))["data"] for n in ("posts", "ratings", "notes")]
types = {t["name"]: t for d in docs for t in d["types"]}
routes = json.load(open(dir + "/all.json"))["data"]["routes"]
sample = {"str": "x", "bool": True, "i64": 1, "f64": 1.5}
def check(value, kind):
    if kind.startswith("Vec<"):
        assert value, "empty list"
        return check(value[0], kind[4:-1])
    assert set(value) == {f["wire"] for f in types[kind]["fields"]}, (value, kind)
ids = {}
for r in routes:
    if r["method"] == "POST" and r["input"]:
        status, text = call("POST", r["path"], {f["wire"]: sample[f["type"]] for f in types[r["input"]]["fields"]})
        assert status == r["status"], (r["id"], status, text)
        check(json.loads(text), r["output"])
        ids[r["path"]] = json.loads(text)["id"]
seen = 0
for r in [r for r in routes if r["method"] == "GET"]:
    values = {"id": ids.get(r["path"].split("/{")[0]), "team": 7, "note": 9}
    path = re.sub(r"\{(\w+)\}", lambda m: str(values[m[1]]), r["path"])
    if any(p["name"] == "after" for p in r["params"]):
        path += "?after=0"
    status, text = call("GET", path)
    assert status == r["status"], (r["id"], path, status, text)
    if r["output"] != "str":
        check(json.loads(text), r["output"])
    seen += 1
locked = call("GET", "/teams/7/notes/0")[0]
assert locked == 423, locked
assert seen == 6 and call("GET", "/orphan")[0] == 404
print(f"{seen} GET routes answer as reported")
PY
kill "$pid"; wait "$pid" || :; pid=

cd "$dir"
"$cli" new plain --db none --moskito "$root" > /dev/null
cd plain
run 0 inspect --json
json 'assert [r["id"] for r in d["data"]["routes"]] == ["root.health"]'
cd "$dir"
"$cli" new pg --db postgres --moskito "$root" > /dev/null
cd pg
"$cli" generate resource posts title:string > /dev/null
run 0 inspect posts.get --json
json 'assert d["data"]["routes"][0]["path"] == "/posts/{id}"'
echo "inspect smoke passed"
