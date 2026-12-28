#!/bin/sh
# Usage: cli/tests/cloudflare.sh [none|sqlite]. The parts can run side by side on different WORKER_PORTs.
# Live end-to-end verification of `moskito generate cloudflare` under `wrangler dev --local`.
# Covers: PostgreSQL refusal, --db none stateless Worker, and --db sqlite Durable Object CRUD,
# filters, joins, unique 409, foreign-key 409 (PRAGMA foreign_keys = ON), and persistence across restart.
set -eu

part=${1:-all}

root=$(cd "$(dirname "$0")/../.." && pwd)
W_PORT=${WORKER_PORT:-18862}
W_INSP=${WORKER_INSPECTOR_PORT:-18863}

dir=$(mktemp -d)
w_pid=
stop_worker() {
  [ -n "$w_pid" ] && kill "$w_pid" 2>/dev/null || true
  wait "$w_pid" 2>/dev/null || true
  w_pid=
}
trap 'stop_worker; rm -rf "$dir"' EXIT

cli=$dir/moskito
(cd "$root" && blood build moskito.cli.main --dev -o "$cli")

wrangler=${WRANGLER:-}
if [ -z "$wrangler" ] && [ -x "$root/examples/worker/node_modules/.bin/wrangler" ]; then
  wrangler="$root/examples/worker/node_modules/.bin/wrangler"
fi
if [ -z "$wrangler" ]; then
  mkdir -p "$dir/tools"
  (cd "$dir/tools" && npm init -y >/dev/null 2>&1 && npm install --no-audit --no-fund wrangler >/dev/null 2>&1)
  wrangler="$dir/tools/node_modules/.bin/wrangler"
fi

start_worker() {
  wdir=$1
  state=$2
  (cd "$wdir" && WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true \
    "$wrangler" dev --local --port "$W_PORT" --inspector-port "$W_INSP" \
    --persist-to "$state" >"$dir/worker.log" 2>&1) &
  w_pid=$!
  for _ in $(seq 1 480); do
    if curl -sSf "http://127.0.0.1:$W_PORT/" >/dev/null 2>&1; then return 0; fi
    sleep 0.25
  done
  cat "$dir/worker.log"
  return 1
}

if [ "$part" != sqlite ]; then
# 1. PostgreSQL projects must be refused cleanly without touching files
cd "$dir"
"$cli" new pgapp --db postgres --moskito "$root" >/dev/null
cd "$dir/pgapp"
before=$(cksum workspace.blood)
rc=0; "$cli" generate cloudflare --moskito "$root" --json >"$dir/pg.json" || rc=$?
[ "$rc" = 1 ]
grep -q 'PostgreSQL' "$dir/pg.json"
[ ! -e worker ]
[ "$before" = "$(cksum workspace.blood)" ]
echo "ok: postgres project refused"

# 2. Stateless (--db none) project builds and serves under wrangler dev --local
cd "$dir"
"$cli" new plain --db none --moskito "$root" >/dev/null
cd "$dir/plain"
"$cli" generate cloudflare --moskito "$root" >/dev/null
blood check
blood lint >"$dir/lint" 2>&1 || { cat "$dir/lint"; exit 1; }
grep -q '^ok: 0 lint findings' "$dir/lint"
blood test
start_worker "$dir/plain/worker" "$dir/plain-state"
hdr=$(curl -sS -D - -o "$dir/plain.body" "http://127.0.0.1:$W_PORT/")
[ "$(cat "$dir/plain.body")" = "ok" ]
echo "$hdr" | grep -qi '^x-request-id:'
echo "$hdr" | grep -qi '^x-content-type-options: nosniff'
stop_worker
echo "ok: --db none stateless worker built and answered"

fi
[ "$part" != none ] || { echo "CLI CLOUDFLARE SMOKE PASSED ($part)"; exit; }

# 3. SQLite project with users + posts (author:users reference, filters, join, FK, unique)
cd "$dir"
"$cli" new blog --db sqlite --moskito "$root" >/dev/null
cd "$dir/blog"
"$cli" generate resource users email:string:unique name:string >/dev/null
"$cli" generate resource posts title:string body:text author:users published:bool >/dev/null

# Dry-run leaves workspace untouched
before=$(cksum workspace.blood)
"$cli" generate cloudflare --moskito "$root" --dry-run --json >"$dir/dry.json"
grep -q '"dry_run":true' "$dir/dry.json"
[ ! -e worker ]
[ "$before" = "$(cksum workspace.blood)" ]

# Real generate + refusal on second run
"$cli" generate cloudflare --moskito "$root" >/dev/null
before_w=$(cksum workspace.blood worker/worker.mjs)
rc=0; "$cli" generate cloudflare --moskito "$root" --json >"$dir/dup.json" || rc=$?
[ "$rc" = 1 ]
grep -q 'Already exists' "$dir/dup.json"
[ "$before_w" = "$(cksum workspace.blood worker/worker.mjs)" ]

blood check
blood lint >"$dir/lint" 2>&1 || { cat "$dir/lint"; exit 1; }
grep -q '^ok: 0 lint findings' "$dir/lint"
blood test

start_worker "$dir/blog/worker" "$dir/blog-state"
BASE="http://127.0.0.1:$W_PORT" node - <<'EOF'
import assert from 'node:assert/strict';

const BASE = process.env.BASE;
const json = (obj) => ({ headers: { 'content-type': 'application/json' }, body: JSON.stringify(obj) });
async function call(method, path, opts = {}) {
  const res = await fetch(BASE + path, { method, ...opts });
  const text = await res.text();
  return { status: res.status, headers: res.headers, text, data: text && text.startsWith('{') || text.startsWith('[') ? JSON.parse(text) : text };
}

assert.equal((await call('GET', '/')).text, 'ok');

// Users + unique 409
const u1 = await call('POST', '/users', json({ email: 'ada@example.test', name: 'Ada' }));
assert.equal(u1.status, 201);
const dup = await call('POST', '/users', json({ email: 'ada@example.test', name: 'Ada 2' }));
assert.equal(dup.status, 409, `duplicate unique email must be 409, got ${dup.status}: ${dup.text}`);
const u2 = await call('POST', '/users', json({ email: 'grace@example.test', name: 'Grace' }));
assert.equal(u2.status, 201);

// Posts + foreign key 409 (both bad child author_id and deleting referenced parent user)
const p1 = await call('POST', '/posts', json({ title: 'First', body: 'Hello edge', author_id: u1.data.id, published: true }));
assert.equal(p1.status, 201);
const p2 = await call('POST', '/posts', json({ title: 'Draft', body: 'Hidden', author_id: u2.data.id, published: false }));
assert.equal(p2.status, 201);

const badRef = await call('POST', '/posts', json({ title: 'Orphan', body: 'Bad fk', author_id: 99999, published: true }));
assert.equal(badRef.status, 409, `bad foreign key must be 409 (PRAGMA foreign_keys = ON), got ${badRef.status}: ${badRef.text}`);

const delUsed = await call('DELETE', `/users/${u1.data.id}`);
assert.equal(delUsed.status, 409, `deleting referenced user must be 409 (PRAGMA foreign_keys = ON), got ${delUsed.status}: ${delUsed.text}`);

// Filters, join, pagination, validation, update, delete
const f1 = await call('GET', `/posts?author_id=${u1.data.id}&published=true`);
assert.equal(f1.status, 200);
assert.deepEqual(f1.data.map((r) => r.id), [p1.data.id]);

const f2 = await call('GET', `/posts?author_id=${u1.data.id}&published=false`);
assert.equal(f2.status, 200);
assert.deepEqual(f2.data, []);

const joined = await call('GET', `/posts/${p1.data.id}/author`);
assert.equal(joined.status, 200);
assert.equal(joined.data.email, 'ada@example.test');
assert.equal(joined.data.name, 'Ada');

const page2 = await call('GET', `/posts?after=${p1.data.id}`);
assert.equal(page2.status, 200);
assert.deepEqual(page2.data.map((r) => r.id), [p2.data.id]);

assert.equal((await call('GET', '/posts/abc')).status, 400);
assert.equal((await call('POST', '/posts', { headers: { 'content-type': 'application/json' }, body: '{"title":' })).status, 422);

const upd = await call('PUT', `/posts/${p1.data.id}`, json({ title: 'Edited', body: 'Updated on DO', author_id: u1.data.id, published: false }));
assert.equal(upd.status, 200);
assert.equal(upd.data.title, 'Edited');
assert.equal(upd.data.published, false);

assert.equal((await call('DELETE', `/posts/${p2.data.id}`)).status, 204);
assert.equal((await call('GET', `/posts/${p2.data.id}`)).status, 404);
// Now u2 has no referencing posts, so deleting u2 succeeds.
assert.equal((await call('DELETE', `/users/${u2.data.id}`)).status, 204);
console.log('ok: CRUD, filters, join, unique 409, foreign-key 409');
EOF

# Restart wrangler dev and confirm Durable Object SQLite persisted the data
stop_worker
start_worker "$dir/blog/worker" "$dir/blog-state"
BASE="http://127.0.0.1:$W_PORT" node - <<'EOF'
import assert from 'node:assert/strict';
const BASE = process.env.BASE;
const p1 = await (await fetch(BASE + '/posts/1')).json();
assert.equal(p1.title, 'Edited');
assert.equal(p1.published, false);
const author = await (await fetch(BASE + '/posts/1/author')).json();
assert.equal(author.email, 'ada@example.test');
const users = await (await fetch(BASE + '/users')).json();
assert.equal(users.length, 1);
assert.equal(users[0].email, 'ada@example.test');
console.log('ok: data persisted across wrangler dev restart');
EOF

echo "CLI CLOUDFLARE SMOKE PASSED ($part)"
