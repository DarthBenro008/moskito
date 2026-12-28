#!/bin/sh
# Live end-to-end verification on ports 18856-18858:
# - Compares Cloudflare Worker (wrangler dev --local) against the native server of the same service.
# - Verifies HTTP parity, binary/128KiB bodies, repeated headers & Set-Cookie,
#   DO SQLite changes() parity on an indexed table (UPDATE/DELETE 0/1/3 + DDL),
#   moskito.web.Stack (1,000 concurrent unique X-Request-Ids, 500 cause in log only,
#   trapped request leaves no stale request ID), 64-bit ints across restart, and 100k memory soak.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)

W_PORT=${WORKER_PORT:-18856}
W_INSP=${WORKER_INSPECTOR_PORT:-18857}
N_PORT=${NATIVE_PORT:-18858}

tmp=$(mktemp -d)
w_pid=
n_pid=
cleanup() {
  [ -n "$w_pid" ] && kill "$w_pid" 2>/dev/null || true
  [ -n "$n_pid" ] && kill "$n_pid" 2>/dev/null || true
  wait "$w_pid" 2>/dev/null || true
  wait "$n_pid" 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT

# 1. Build the native server. Wrangler builds the Worker.
native_bin="$tmp/worker-native"
if [ -n "${NATIVE_BIN:-}" ] && [ -x "$NATIVE_BIN" ]; then
  native_bin="$NATIVE_BIN"
else
  (cd "$root" && blood build worker.native.main --dev -o "$native_bin")
fi

# 2. Start native server and wrangler dev (local mode only, metrics off)
start_native() {
  PORT="$N_PORT" DB_PATH="$tmp/native.db" \
    GREETING="hello-from-cloudflare" APP_SECRET="s3cr3t-local" \
    "$native_bin" >"$tmp/native.log" 2>&1 &
  n_pid=$!
  for _ in $(seq 1 40); do
    if curl -sSf "http://127.0.0.1:$N_PORT/health" >/dev/null 2>&1; then return 0; fi
    sleep 0.25
  done
  cat "$tmp/native.log"
  return 1
}

start_worker() {
  (cd "$here" && WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true \
    ./node_modules/.bin/wrangler dev --local --port "$W_PORT" --inspector-port "$W_INSP" \
    --persist-to "$tmp/cf-state" >"$tmp/worker.log" 2>&1) &
  w_pid=$!
  for _ in $(seq 1 480); do
    if curl -sSf "http://127.0.0.1:$W_PORT/health" >/dev/null 2>&1; then return 0; fi
    sleep 0.25
  done
  cat "$tmp/worker.log"
  return 1
}

stop_worker() {
  [ -n "$w_pid" ] && kill "$w_pid" 2>/dev/null || true
  wait "$w_pid" 2>/dev/null || true
  w_pid=
}

start_native
start_worker

# 3. Parity suite + worker-specific checks
WORKER_URL="http://127.0.0.1:$W_PORT" NATIVE_URL="http://127.0.0.1:$N_PORT" WORKER_LOG="$tmp/worker.log" node - <<'EOF'
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const W = process.env.WORKER_URL;
const N = process.env.NATIVE_URL;
const LOG = process.env.WORKER_LOG;

async function req(base, path, opts = {}) {
  const res = await fetch(base + path, opts);
  const buf = new Uint8Array(await res.arrayBuffer());
  const setCookies = typeof res.headers.getSetCookie === 'function' ? res.headers.getSetCookie() : [];
  return {
    status: res.status,
    contentType: res.headers.get('content-type') ?? '',
    allow: res.headers.get('allow') ?? '',
    xRepeat: res.headers.get('x-repeat') ?? '',
    xByteLen: res.headers.get('x-byte-len') ?? '',
    xRequestId: res.headers.get('x-request-id') ?? '',
    xContentTypeOptions: res.headers.get('x-content-type-options') ?? '',
    contentLength: res.headers.get('content-length') ?? '',
    setCookies,
    body: buf,
    text: new TextDecoder().decode(buf),
  };
}

async function compare(label, path, opts = {}, check = {}) {
  const [wr, nr] = await Promise.all([req(W, path, opts), req(N, path, opts)]);
  assert.equal(wr.status, nr.status, `${label}: status mismatch worker=${wr.status} native=${nr.status}`);
  if (check.wantStatus !== undefined) assert.equal(wr.status, check.wantStatus, `${label}: unexpected status ${wr.status}`);
  if (check.ct !== false) assert.equal(wr.contentType, nr.contentType, `${label}: content-type worker=${wr.contentType} native=${nr.contentType}`);
  if (check.allow) assert.equal(wr.allow, nr.allow, `${label}: Allow mismatch`);
  if (check.cookies) assert.deepEqual(wr.setCookies, nr.setCookies, `${label}: Set-Cookie mismatch`);
  if (check.xRepeat) assert.equal(wr.xRepeat, nr.xRepeat, `${label}: X-Repeat mismatch`);
  if (check.xByteLen) assert.equal(wr.xByteLen, nr.xByteLen, `${label}: X-Byte-Len mismatch`);
  if (check.contentLength) assert.equal(wr.contentLength, nr.contentLength, `${label}: Content-Length mismatch`);
  assert.equal(wr.xContentTypeOptions, 'nosniff', `${label}: missing security header`);
  assert.ok(wr.xRequestId.length > 0, `${label}: missing X-Request-Id`);
  assert.deepEqual(wr.body, nr.body, `${label}: body mismatch\n  worker: ${wr.text}\n  native: ${nr.text}`);
  console.log(`parity ok: ${label} (${wr.status})`);
  return wr;
}

const postJson = (body) => ({ method: 'POST', headers: { 'content-type': 'application/json' }, body });

// Core HTTP, routing, headers, validation
await compare('GET /health', '/health', {}, { wantStatus: 200 });
await compare('HEAD /health', '/health', { method: 'HEAD' }, { wantStatus: 200, contentLength: true });
await compare('GET /posts/abc (400 StrictParams)', '/posts/abc', {}, { wantStatus: 400 });
await compare('GET /nope (404)', '/nope', {}, { wantStatus: 404 });
await compare('DELETE /health (405)', '/health', { method: 'DELETE' }, { wantStatus: 405, allow: true });
await compare('POST /posts bad JSON (422)', '/posts', postJson('{"title":1}'), { wantStatus: 422 });
await compare('GET /headers (repeated Set-Cookie + X-Repeat)', '/headers', {}, { wantStatus: 200, cookies: true, xRepeat: true });

// Binary body (small + 128 KiB large > 64 KiB scratch cap)
const binSmall = new Uint8Array([0, 1, 2, 127, 128, 254, 255, 0, 42]);
await compare('POST /bin small binary', '/bin', { method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body: binSmall }, { wantStatus: 200, xByteLen: true });
const binLarge = new Uint8Array(131072);
for (let i = 0; i < binLarge.length; i++) binLarge[i] = (i * 31 + 17) & 255;
await compare('POST /bin 128 KiB large binary', '/bin', { method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body: binLarge }, { wantStatus: 200, xByteLen: true });

// Indexed-table exec() row-count parity (DDL + INSERT/UPDATE/DELETE of 0, 1, 3 rows)
const chg = await compare('POST /posts/changes-check (indexed UPDATE/DELETE 0/1/3 + DDL)', '/posts/changes-check', { method: 'POST' }, { wantStatus: 200 });
const counts = JSON.parse(chg.text);
assert.deepEqual(counts.slice(5), [0, 1, 3, 0, 1, 3], `expected UPDATE/DELETE [0,1,3,0,1,3], got ${chg.text}`);
assert.equal(counts[2], 1, 'INSERT 1 row must report 1 (not index-inflated)');
assert.equal(counts[3], 3, 'INSERT 3 rows must report 3 (not index-inflated)');
console.log(`changes() exact parity with native SQLite: ${chg.text}`);

// Database CRUD + 64-bit ints + rollback parity
await compare('POST /posts i64.MAX', '/posts', postJson('{"title":"MaxPost","body":"héllo 🚀 日本語","published":true,"big":9223372036854775807}'), { wantStatus: 201 });
await compare('POST /posts i64.MIN', '/posts', postJson('{"title":"MinPost","body":"exact min","published":false,"big":-9223372036854775808}'), { wantStatus: 201 });
await compare('POST /posts duplicate title -> 409 rollback', '/posts', postJson('{"title":"MaxPost","body":"orphan must rollback","published":true,"big":1}'), { wantStatus: 409 });
const list1 = await compare('GET /posts after rollback (only 2 rows)', '/posts', {}, { wantStatus: 200 });
assert.equal(JSON.parse(list1.text).length, 2, 'rollback failed: orphan row remained');
await compare('POST /posts temp for delete', '/posts', postJson('{"title":"Temp","body":"bye","published":false,"big":0}'), { wantStatus: 201 });
await compare('DELETE /posts/3', '/posts/3', { method: 'DELETE' }, { wantStatus: 204 });
await compare('GET /posts/3 after delete (404)', '/posts/3', {}, { wantStatus: 404 });

// Env, Secret, Clock, RequestId propagation
const info1 = await req(W, '/info', { headers: { 'X-Request-Id': 'req-check-1' } });
const j1 = JSON.parse(info1.text);
assert.equal(j1.greeting, 'hello-from-cloudflare');
assert.equal(j1.has_secret, true);
assert.ok(j1.wall_ns > 1_700_000_000_000_000_000, 'wall_ns must be recent UTC ns');
assert.equal(info1.xRequestId, 'req-check-1');
assert.equal(j1.request_id, 'req-check-1');
const info2 = await req(W, '/info');
const j2 = JSON.parse(info2.text);
assert.equal(info2.xRequestId, j2.request_id);
assert.notEqual(j2.request_id, 'req-check-1');
assert.equal(j2.request_id.length, 36);
console.log('worker ok: Env, Secret, Clock, RequestId propagation');

// moskito.web.Stack: 1,000 concurrent requests -> 1,000 unique X-Request-Ids
const ids = new Set();
const BATCH = 100, ROUNDS = 10;
for (let r = 0; r < ROUNDS; r++) {
  const resps = await Promise.all(Array.from({ length: BATCH }, () => fetch(W + '/health')));
  for (const resp of resps) {
    assert.equal(resp.status, 200);
    await resp.text();
    const id = resp.headers.get('x-request-id') ?? '';
    assert.equal(id.length, 36, `expected 36-char UUID, got ${id}`);
    ids.add(id);
  }
}
assert.equal(ids.size, BATCH * ROUNDS, `expected 1000 unique X-Request-Ids, got ${ids.size}`);
console.log(`worker ok: ${ids.size} concurrent requests produced ${ids.size} unique X-Request-Ids`);

// moskito.web.Stack: 500 hides its cause from the client and writes it only to the log
const failRes = await req(W, '/fail', { headers: { 'X-Request-Id': 'fail-trace-500' } });
assert.equal(failRes.status, 500);
assert.equal(failRes.xRequestId, 'fail-trace-500');
assert.ok(!failRes.text.includes('secret-internal-cause-42'), `500 leaked internal cause to client: ${failRes.text}`);
assert.ok(failRes.text.includes('"request_id":"fail-trace-500"'), `500 missing request_id: ${failRes.text}`);
// Wait briefly for wrangler dev to flush stdout/stderr log line
await new Promise((r) => setTimeout(r, 150));
const logText = readFileSync(LOG, 'utf8');
assert.ok(
  logText.includes('secret-internal-cause-42') && logText.includes('fail-trace-500'),
  '500 internal cause and request_id must appear in worker log',
);
console.log('worker ok: 500 kept cause in worker log only');

// Trap recovery: clean 500, re-instantiate, and leave no stale request_id behind
const trapped = await req(W, '/trap', { headers: { 'X-Request-Id': 'stale-trap-id' } });
assert.equal(trapped.status, 500, `expected 500 on trap, got ${trapped.status}`);
const afterTrap = await req(W, '/info');
assert.equal(afterTrap.status, 200);
const afterJson = JSON.parse(afterTrap.text);
assert.equal(afterTrap.xRequestId, afterJson.request_id);
assert.notEqual(afterJson.request_id, 'stale-trap-id', 'stale request_id leaked across trap');
assert.equal(afterJson.request_id.length, 36);
console.log('worker ok: trap returned clean 500, re-instantiated, and left no stale request_id');

// 20-way DO SQLite race + 413 body limit
const raceStatuses = await Promise.all(
  Array.from({ length: 20 }, (_, i) =>
    fetch(W + '/posts', postJson(JSON.stringify({ title: 'Race', body: String(i), published: true, big: 9007199254740993 }))).then((r) => r.status)
  ),
);
assert.equal(raceStatuses.filter((s) => s === 201).length, 1, 'race expected 1x 201');
assert.equal(raceStatuses.filter((s) => s === 409).length, 19, 'race expected 19x 409');
console.log('worker ok: 20-way DO SQLite race (1x 201, 19x 409)');

const over = await req(W, '/bin', {
  method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body: new Uint8Array(4 * 1024 * 1024 + 16),
});
assert.equal(over.status, 413, `expected 413 for >4MiB body, got ${over.status}`);
console.log('worker ok: 413 oversized body rejected');
EOF

# 4. Restart wrangler dev and verify DO SQLite persistence + exact 64-bit ints survive restart
stop_worker
start_worker
WORKER_URL="http://127.0.0.1:$W_PORT" node - <<'EOF'
import assert from 'node:assert/strict';
const W = process.env.WORKER_URL;
const p1 = await (await fetch(W + '/posts/1')).text();
const p2 = await (await fetch(W + '/posts/2')).text();
assert.ok(p1.includes('"big":9223372036854775807'), `p1 lost i64.MAX across restart: ${p1}`);
assert.ok(p2.includes('"big":-9223372036854775808'), `p2 lost i64.MIN across restart: ${p2}`);
console.log('worker ok: Durable Object SQLite persisted exact 64-bit ints across restart');
EOF

# 5. 100,000-request soak test watching Wasm linear memory (no leak!) + trap re-instantiation
WASM_PATH="$here/dist/worker.wasm" WORKER_JS="$root/packages/cloudflare/worker.mjs" node - <<'EOF'
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { createHandler } = await import(pathToFileURL(process.env.WORKER_JS).href);
const mod = new WebAssembly.Module(readFileSync(process.env.WASM_PATH));
let logCalls = 0;
const handler = createHandler(mod, { onTrap: () => {}, imports: { cf_log: () => { logCalls++; } } });
const enc = new TextEncoder();
const env = { GREETING: 'soak', APP_SECRET: 's3cr3t-local' };

const cases = [
  [enc.encode('GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 200],
  [enc.encode('POST /bin HTTP/1.1\r\nHost: localhost\r\nContent-Length: 4\r\n\r\n'), new Uint8Array([0, 1, 128, 255]), 200],
  [enc.encode('GET /headers HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 200],
  [enc.encode('GET /info HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 200],
  [enc.encode('GET /posts/abc HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 400],
  [enc.encode('GET /nope HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 404],
  [enc.encode('DELETE /health HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 405],
  [enc.encode('POST /posts HTTP/1.1\r\nHost: localhost\r\nContent-Length: 11\r\n\r\n'), enc.encode('{"title":1}'), 422],
  [enc.encode('GET /fail HTTP/1.1\r\nHost: localhost\r\n\r\n'), new Uint8Array(0), 500],
];
const bigBody = new Uint8Array(131072); bigBody.fill(0x42);
const bigHead = enc.encode(`POST /bin HTTP/1.1\r\nHost: localhost\r\nContent-Length: ${bigBody.byteLength}\r\n\r\n`);
const statusOf = (res) => { assert.ok(res.frame); return new DataView(res.frame.buffer, res.frame.byteOffset, 2).getUint16(0, true); };

for (let i = 0; i < 1000; i++) {
  const [h, b, want] = cases[i % cases.length];
  assert.equal(statusOf(handler.dispatchBytes(h, b, env)), want);
}
assert.equal(statusOf(handler.dispatchBytes(bigHead, bigBody, env)), 200);
const before = handler.stats();

const N_SOAK = 100_000;
const t0 = performance.now();
for (let i = 0; i < N_SOAK; i++) {
  if (i > 0 && i % 10_000 === 0) assert.equal(statusOf(handler.dispatchBytes(bigHead, bigBody, env)), 200);
  else { const [h, b, want] = cases[i % cases.length]; assert.equal(statusOf(handler.dispatchBytes(h, b, env)), want); }
}
const elapsedMs = performance.now() - t0;
const after = handler.stats();
assert.equal(after.memoryBytes, before.memoryBytes, `Wasm linear memory grew: ${before.memoryBytes} -> ${after.memoryBytes}`);
assert.ok(after.inCap <= 65536 && after.outCap <= 65536, `retained buffers exceeded 64KiB cap: in=${after.inCap} out=${after.outCap}`);
assert.equal(after.instantiations, 1, 'router must stay compiled once across all 100k requests');
assert.ok(logCalls >= N_SOAK, `expected >=${N_SOAK} cf_log calls during soak, got ${logCalls}`);
console.log(`soak ok: ${N_SOAK} requests in ${elapsedMs.toFixed(1)} ms (${Math.round(N_SOAK / (elapsedMs / 1000))} req/s), memory=${after.memoryBytes} B (0 B growth), logs=${logCalls}`);

const trapRes = handler.dispatchBytes(enc.encode('GET /trap HTTP/1.1\r\nHost: localhost\r\nX-Request-Id: stale\r\n\r\n'), new Uint8Array(0), env);
assert.equal(trapRes.status, 500);
assert.equal(trapRes.trapped, true);
assert.equal(statusOf(handler.dispatchBytes(cases[0][0], cases[0][1], env)), 200);
const postTrap = handler.stats();
assert.equal(postTrap.traps, 1);
assert.equal(postTrap.instantiations, 2);
console.log(`trap recovery ok: traps=${postTrap.traps}, instantiations=${postTrap.instantiations}`);
EOF

echo "ALL SMOKE CHECKS PASSED"
