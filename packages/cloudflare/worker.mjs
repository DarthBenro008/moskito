// Moskito Cloudflare Workers runtime glue (zero runtime dependencies).
const enc = new TextEncoder(), dec = new TextDecoder(), EMPTY = new Uint8Array(0);
const MAX_BODY = 4 << 20, MAX_HEAD = 64 << 10, MAX_RESP = 16 << 20, INIT_BUF = 16384, MAX_RETAIN = 65536;
const MIN_SAFE = BigInt(Number.MIN_SAFE_INTEGER), MAX_SAFE = BigInt(Number.MAX_SAFE_INTEGER);
const ERR = { conn: -1, busy: -2, unique: -4, fk: -5, constraint: -6, syntax: -7, notFound: -8, decode: -9, tx: -10, usage: -11, internal: -12 };

const memU8 = (e, p, n) => new Uint8Array(e.memory.buffer, p >>> 0, n >>> 0);
const problem = (status, title, detail) =>
  new Response(JSON.stringify({ type: 'about:blank', title, status, detail }), {
    status, headers: { 'content-type': 'application/problem+json' },
  });

function formatTrap(e, err) {
  if (typeof e?.__blood_last_trap_ptr === 'function' && e.memory) {
    const ptr = e.__blood_last_trap_ptr() >>> 0, buf = e.memory.buffer;
    if (ptr && ptr + 16 <= buf.byteLength) {
      const dv = new DataView(buf, ptr, 16);
      const kind = dv.getUint32(0, true), expr = dv.getUint32(4, true), fw = dv.getUint32(8, true), fl = dv.getUint32(12, true);
      if (kind || expr || fw || fl) {
        const fn = fl && fw + fl <= buf.byteLength ? dec.decode(new Uint8Array(buf, fw, fl)) : '';
        return `Blood Wasm trap kind=${kind} expr=${expr}${fn ? ` in ${fn}` : fw ? ` (fn #${fw})` : ''}`;
      }
    }
  }
  return err instanceof Error ? err.message : String(err);
}

function buildHead(request, bodyLen) {
  const url = new URL(request.url);
  const clean = (s) => s.replace(/[\r\n\0]+/g, ' ');
  const lines = [`${request.method.toUpperCase()} ${(url.pathname || '/') + url.search} HTTP/1.1`];
  let hasHost = false;
  for (const [k, v] of request.headers.entries()) {
    const low = k.toLowerCase();
    if (low === 'transfer-encoding' || low === 'content-length') continue;
    if (low === 'host') hasHost = true;
    lines.push(`${clean(k)}: ${clean(v)}`);
  }
  if (!hasHost) lines.push(`Host: ${clean(url.host || 'localhost')}`);
  if (bodyLen > 0) lines.push(`Content-Length: ${bodyLen}`);
  return enc.encode(lines.join('\r\n') + '\r\n\r\n');
}

function parseResponse(frame) {
  if (frame.byteLength < 12) return problem(500, 'Internal Server Error', 'Malformed Wasm response');
  const dv = new DataView(frame.buffer, frame.byteOffset, frame.byteLength);
  const status = dv.getUint16(0, true), flags = dv.getUint16(2, true);
  const hdrLen = dv.getUint32(4, true), bodyLen = dv.getUint32(8, true);
  if (12 + hdrLen + bodyLen > frame.byteLength) return problem(500, 'Internal Server Error', 'Truncated Wasm response');
  const headers = new Headers();
  if (hdrLen) {
    for (const line of dec.decode(frame.subarray(12, 12 + hdrLen)).split('\r\n')) {
      const c = line.indexOf(':');
      if (c > 0) headers.append(line.slice(0, c).trim(), line.slice(c + 1).trim());
    }
  }
  if ((flags & 1) === 0) return new Response(null, { status, headers });
  return new Response(bodyLen ? frame.slice(12 + hdrLen, 12 + hdrLen + bodyLen) : EMPTY, { status, headers });
}

// ── Durable Object SQLite helpers (lossless 64-bit i64 + REAL/INTEGER preservation) ──────────

function mapSqliteErr(err) {
  const m = String(err?.message ?? err ?? '');
  if (/CONSTRAINT_(UNIQUE|PRIMARYKEY|ROWID)|UNIQUE constraint/.test(m)) return ERR.unique;
  if (/CONSTRAINT_FOREIGNKEY|FOREIGN KEY constraint/.test(m)) return ERR.fk;
  if (/SQLITE_CONSTRAINT|constraint failed/.test(m)) return ERR.constraint;
  if (/SQLITE_BUSY|database is locked/.test(m)) return ERR.busy;
  if (/no such (table|column)/.test(m)) return ERR.notFound;
  if (/syntax error|incomplete input/.test(m)) return ERR.syntax;
  if (/transaction|SAVEPOINT/.test(m)) return ERR.tx;
  return ERR.internal;
}

function walkSql(sql, fn) {
  for (let i = 0, d = 0, n = sql.length; i < n; i++) {
    const c = sql[i];
    if (c === '-' && sql[i + 1] === '-') { while (i < n && sql[i] !== '\n') i++; continue; }
    if (c === '/' && sql[i + 1] === '*') { i += 2; while (i + 1 < n && !(sql[i] === '*' && sql[i + 1] === '/')) i++; i++; continue; }
    if (c === "'" || c === '"' || c === '`') { for (i++; i < n; i++) if (sql[i] === c) { if (sql[i + 1] === c) i++; else break; } continue; }
    if (c === '[') { while (i < n && sql[i] !== ']') i++; continue; }
    if (c === '(') d++; else if (c === ')' && d > 0) d--;
    if (fn(i, c, d) === false) break;
  }
}

const stripSemi = (s) => s.trim().replace(/;+\s*$/, '');
const typedExpr = (e) => `typeof(${e}), CASE WHEN typeof(${e})='integer' THEN CAST(${e} AS TEXT) ELSE ${e} END`;

function rewriteReturning(sql) {
  const clean = stripSemi(sql);
  let pos = -1;
  walkSql(clean, (i, c, d) => {
    if (d === 0 && (c === 'R' || c === 'r') && clean.slice(i, i + 9).toUpperCase() === 'RETURNING'
        && !/[A-Za-z0-9_$]/.test(clean[i - 1] ?? ' ') && !/[A-Za-z0-9_$]/.test(clean[i + 9] ?? ' ')) pos = i;
  });
  if (pos < 0) return null;
  const list = clean.slice(pos + 9).trim(), exprs = [];
  let start = 0;
  walkSql(list, (i, c, d) => { if (d === 0 && c === ',') { exprs.push(list.slice(start, i).trim()); start = i + 1; } });
  exprs.push(list.slice(start).trim());
  const cols = [], proj = [];
  for (const raw of exprs) {
    if (!raw || raw === '*' || raw.endsWith('.*')) return null;
    const m = /^(.*?)\s+AS\s+("([^"]|"")+"|`([^`]|``)+`|[A-Za-z_][A-Za-z0-9_$]*)$/i.exec(raw);
    cols.push((m ? m[2] : raw.slice(raw.lastIndexOf('.') + 1)).replace(/^["`]|["`]$/g, ''));
    proj.push(typedExpr(m ? m[1].trim() : raw));
  }
  return { sql: `${clean.slice(0, pos)}RETURNING ${proj.join(', ')}`, cols };
}

function decodeSqlReq(bytes) {
  const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let off = 0;
  const sqlLen = dv.getUint32(off, true); off += 4;
  let sql = dec.decode(bytes.subarray(off, off + sqlLen)); off += sqlLen;
  const n = dv.getUint32(off, true); off += 4;
  const params = new Array(n), casts = new Set();
  for (let i = 0; i < n; i++) {
    const tag = bytes[off++];
    if (tag === 0) params[i] = null;
    else if (tag === 1) params[i] = bytes[off++] ? 1 : 0;
    else if (tag === 2) {
      const bi = dv.getBigInt64(off, true); off += 8;
      if (bi >= MIN_SAFE && bi <= MAX_SAFE) params[i] = Number(bi);
      else { casts.add(i); params[i] = bi.toString(); }
    } else if (tag === 3) { params[i] = dv.getFloat64(off, true); off += 8; }
    else if (tag === 4 || tag === 5) {
      const len = dv.getUint32(off, true); off += 4;
      params[i] = tag === 4 ? dec.decode(bytes.subarray(off, off + len)) : bytes.slice(off, off + len);
      off += len;
    } else throw new Error(`Invalid SQL tag ${tag}`);
  }
  if (casts.size) {
    const parts = []; let last = 0, pi = 0;
    walkSql(sql, (i, c) => {
      if (c === '?') { if (casts.has(pi)) { parts.push(sql.slice(last, i), 'CAST(? AS INTEGER)'); last = i + 1; } pi++; }
    });
    parts.push(sql.slice(last));
    sql = parts.join('');
  }
  return { sql, params };
}

function encodeRows(cols, rawRows, paired) {
  const colB = cols.map((c) => enc.encode(c)), cells = [];
  let total = 8 + colB.reduce((a, b) => a + 4 + b.byteLength, 0);
  for (const r of rawRows) {
    for (let c = 0; c < cols.length; c++) {
      const typ = paired ? r[c * 2] : null, val = paired ? r[c * 2 + 1] : r[c];
      if (val === null || val === undefined || typ === 'null') { cells.push([0]); total += 1; }
      else if (typ === 'integer' || (!paired && typeof val === 'number' && Number.isSafeInteger(val))) { cells.push([2, BigInt(val)]); total += 9; }
      else if (!paired && typeof val === 'number' && Number.isInteger(val)) throw Object.assign(new Error('i64 precision loss'), { code: ERR.decode });
      else if (typ === 'real' || (!paired && typeof val === 'number')) { cells.push([3, Number(val)]); total += 9; }
      else if (typ === 'text' || (!paired && typeof val === 'string')) { const b = enc.encode(String(val)); cells.push([4, b]); total += 5 + b.byteLength; }
      else { const b = new Uint8Array(val); cells.push([5, b]); total += 5 + b.byteLength; }
    }
  }
  const out = new Uint8Array(total), dv = new DataView(out.buffer);
  let off = 0;
  dv.setUint32(off, colB.length, true); off += 4;
  for (const b of colB) { dv.setUint32(off, b.byteLength, true); off += 4; out.set(b, off); off += b.byteLength; }
  dv.setUint32(off, rawRows.length, true); off += 4;
  for (const [tag, v] of cells) {
    out[off++] = tag;
    if (tag === 2) { dv.setBigInt64(off, v, true); off += 8; }
    else if (tag === 3) { dv.setFloat64(off, v, true); off += 8; }
    else if (tag === 4 || tag === 5) { dv.setUint32(off, v.byteLength, true); off += 4; out.set(v, off); off += v.byteLength; }
  }
  return out;
}

function createDoSqlBridge(ctx, getE) {
  const sql = ctx.storage.sql, cache = new Map(), stack = [];
  let pending = null, nextId = 1n;

  async function openTx(kind, id, seq) {
    let finish, entered;
    const gate = new Promise((r) => { finish = r; }), ready = new Promise((r) => { entered = r; });
    const p = ctx.storage.transaction(async (txn) => { entered(); if ((await gate) === 'rollback') txn.rollback(); });
    await ready;
    stack.push({ kind, id, seq, finish, p, closed: false });
  }
  async function closeTx(e, act) { if (!e.closed) { e.closed = true; e.finish(act); await e.p; } }
  async function abortAll() { while (stack.length) { try { await closeTx(stack.pop(), 'rollback'); } catch {} } }

  function runSql(kind, text, params) {
    if (kind === 0) {
      const cur = sql.exec(text, ...params); for (const _ of cur) {}
      // cur.rowsWritten counts index updates too; SELECT changes() matches sqlite3_changes().
      const changes = [...sql.exec('SELECT changes()').raw()][0][0];
      const out = new Uint8Array(8); new DataView(out.buffer).setBigInt64(0, BigInt(changes), true); return out;
    }
    if (kind === 2) {
      const rw = rewriteReturning(text);
      if (rw) return encodeRows(rw.cols, [...sql.exec(rw.sql, ...params).raw()], true);
    } else {
      let kw = '';
      walkSql(text, (i, c) => { if (/\s/.test(c)) return true; kw = (/^[A-Za-z_]+/.exec(text.slice(i))?.[0] ?? '').toUpperCase(); return false; });
      if (kw === 'SELECT' || kw === 'WITH') {
        const hit = cache.get(text);
        if (hit) return encodeRows(hit.cols, [...sql.exec(hit.wrapped, ...params).raw()], true);
        const cur = sql.exec(text, ...params), cols = [...cur.columnNames], rows = [...cur.raw()];
        if (cols.length) {
          const aliases = cols.map((_, i) => `__c${i}`);
          const wrapped = `WITH __q(${aliases.join(',')}) AS (${stripSemi(text)}) SELECT ${aliases.map(typedExpr).join(',')} FROM __q`;
          if (cache.size >= 256) cache.clear();
          if (rows.some((r) => r.some((v) => typeof v === 'number'))) {
            try { const r2 = [...sql.exec(wrapped, ...params).raw()]; cache.set(text, { cols, wrapped }); return encodeRows(cols, r2, true); } catch {}
          } else cache.set(text, { cols, wrapped });
        }
        return encodeRows(cols, rows, false);
      }
    }
    const cur = sql.exec(text, ...params);
    return encodeRows([...cur.columnNames], [...cur.raw()], false);
  }

  async function endTx(txId, act) {
    const id = BigInt(txId);
    if (act === 'rollback') while (stack.length && stack[stack.length - 1].kind === 'sp' && stack[stack.length - 1].id === id) { try { await closeTx(stack.pop(), 'rollback'); } catch {} }
    const top = stack[stack.length - 1];
    if (!top || top.kind !== 'tx' || top.id !== id) return ERR.tx;
    stack.pop();
    try { await closeTx(top, act); return 0; } catch (err) { return mapSqliteErr(err); }
  }

  const imports = {
    cf_sql_run(kind, reqP, reqL, outP, outC) {
      const e = getE(); pending = null;
      try {
        const { sql: text, params } = decodeSqlReq(memU8(e, reqP, reqL).slice());
        const resp = runSql(kind >>> 0, text, params);
        if (resp.byteLength <= (outC >>> 0)) memU8(e, outP, resp.byteLength).set(resp);
        else pending = resp;
        return resp.byteLength | 0;
      } catch (err) { return (typeof err?.code === 'number' && err.code < 0 ? err.code : mapSqliteErr(err)) | 0; }
    },
    cf_sql_read(outP, outC) {
      const buf = pending; pending = null;
      if (!buf || buf.byteLength > (outC >>> 0)) return ERR.decode;
      memU8(getE(), outP, buf.byteLength).set(buf);
      return buf.byteLength | 0;
    },
    cf_sql_exec_script(p, n) {
      cache.clear();
      try { sql.exec(dec.decode(memU8(getE(), p, n))); return 0; } catch (err) { return mapSqliteErr(err) | 0; }
    },
    cf_sql_begin: new WebAssembly.Suspending(async () => {
      try { const id = nextId++; await openTx('tx', id, 0n); return id; } catch (err) { return BigInt(mapSqliteErr(err)); }
    }),
    cf_sql_commit: new WebAssembly.Suspending((id) => endTx(id, 'commit')),
    cf_sql_rollback: new WebAssembly.Suspending((id) => endTx(id, 'rollback')),
    cf_sql_savepoint: new WebAssembly.Suspending(async (txId, op, seq) => {
      const id = BigInt(txId), sp = BigInt(seq), o = op >>> 0, top = stack[stack.length - 1];
      try {
        if (o === 0) { await openTx('sp', id, sp); return 0; }
        if (o === 1) { if (top && top.kind === 'sp' && top.id === id && top.seq === sp) { stack.pop(); await closeTx(top, 'commit'); } return 0; }
        if (o === 2) { if (!top || top.kind !== 'sp' || top.id !== id || top.seq !== sp) return ERR.tx; stack.pop(); await closeTx(top, 'rollback'); return 0; }
        return ERR.usage;
      } catch (err) { return mapSqliteErr(err); }
    }),
  };
  return { imports, abortAll };
}

// ── Core Worker & Durable Object runtime ─────────────────────────────────────────────────────

export function createHandler(wasmModule, options = {}) {
  const maxBody = options.maxBodyBytes ?? MAX_BODY, useJspi = Boolean(options.useJspi);
  const onTrap = options.onTrap ?? ((msg) => console.error(`[moskito.cloudflare] ${msg}`));
  let state = null, currentEnv = null, instantiations = 0, traps = 0;

  const alloc = (e, n) => { const p = e.blood_alloc(n, 16) >>> 0; if (!p) throw new Error(`Wasm alloc failed (${n} B)`); return p; };

  function makeImports(getE) {
    const extra = typeof options.imports === 'function' ? options.imports(getE) : (options.imports ?? {});
    return {
      env: {
        cf_env_get(np, nl, op, oc) {
          if (!currentEnv) return -1;
          const e = getE(), val = currentEnv[dec.decode(memU8(e, np, nl))];
          if (typeof val !== 'string') return -1;
          const b = enc.encode(val);
          if (b.byteLength <= (oc >>> 0)) memU8(e, op, b.byteLength).set(b);
          return b.byteLength | 0;
        },
        cf_clock_now_ns: () => BigInt(Math.max(0, Math.round((typeof performance !== 'undefined' ? performance.now() : Date.now()) * 1e6))),
        cf_clock_wall_ns: () => BigInt(Date.now()) * 1_000_000n,
        cf_random_fill(p, n) {
          try { for (let off = 0, len = n >>> 0; off < len; off += 65536) crypto.getRandomValues(memU8(getE(), (p >>> 0) + off, Math.min(len - off, 65536))); return 0; }
          catch { return 5; }
        },
        cf_log(p, n) {
          const line = dec.decode(memU8(getE(), p, n));
          (line.includes('"level":"error"') ? console.error : line.includes('"level":"warn"') ? console.warn : console.log)(line);
        },
        cf_sql_run: () => ERR.conn, cf_sql_read: () => ERR.conn, cf_sql_exec_script: () => ERR.conn,
        cf_sql_begin: () => BigInt(ERR.conn), cf_sql_commit: () => ERR.conn, cf_sql_rollback: () => ERR.conn, cf_sql_savepoint: () => ERR.conn,
        ...extra,
      },
    };
  }

  function ensureInstance() {
    if (state) return state;
    let eRef = null;
    const e = new WebAssembly.Instance(wasmModule, makeImports(() => eRef)).exports;
    eRef = e;
    if (typeof e.__wasm_call_ctors === 'function') e.__wasm_call_ctors();
    const app = e.moskito_init();
    if (!app) throw new Error('moskito_init failed');
    instantiations += 1;
    state = {
      e, app, inPtr: alloc(e, INIT_BUF), inCap: INIT_BUF, outPtr: alloc(e, INIT_BUF), outCap: INIT_BUF,
      handleFn: useJspi ? WebAssembly.promising(e.moskito_handle) : e.moskito_handle,
      migrateFn: typeof e.moskito_migrate === 'function' ? (useJspi ? WebAssembly.promising(e.moskito_migrate) : e.moskito_migrate) : null,
    };
    return state;
  }

  function stageBuf(s, need, isIn) {
    const pKey = isIn ? 'inPtr' : 'outPtr', cKey = isIn ? 'inCap' : 'outCap';
    if (need <= s[cKey]) return { ptr: s[pKey], temp: 0 };
    if (need <= MAX_RETAIN) {
      let cap = s[cKey]; while (cap < need) cap = Math.min(cap * 2, MAX_RETAIN);
      s.e.blood_free(s[pKey], s[cKey]);
      s[pKey] = alloc(s.e, cap); s[cKey] = cap;
      return { ptr: s[pKey], temp: 0 };
    }
    const ptr = alloc(s.e, need);
    return { ptr, temp: ptr };
  }

  function finishOutput(s, needed) {
    if (!needed || needed > MAX_RESP) return { status: 500, frame: null };
    if (needed <= s.outCap) return { status: 0, frame: memU8(s.e, s.outPtr, needed).slice() };
    const { ptr, temp } = stageBuf(s, needed, false);
    try {
      const got = s.e.moskito_read_response(s.app, ptr, needed) >>> 0;
      return got === needed ? { status: 0, frame: memU8(s.e, ptr, got).slice() } : { status: 500, frame: null };
    } finally { if (temp) s.e.blood_free(temp, needed); }
  }

  function onErr(e, err, temp, totalIn) {
    if (err instanceof WebAssembly.RuntimeError) { traps += 1; onTrap(formatTrap(e, err)); state = null; return { status: 500, frame: null, trapped: true }; }
    if (temp) { try { e.blood_free(temp, totalIn); } catch {} }
    throw err;
  }

  function dispatchBytes(headBytes, bodyBytes, env) {
    if (headBytes.byteLength > MAX_HEAD) return { status: 431, frame: null };
    if (bodyBytes.byteLength > maxBody) return { status: 413, frame: null };
    const s = ensureInstance(), totalIn = 8 + headBytes.byteLength + bodyBytes.byteLength;
    const { ptr, temp } = stageBuf(s, totalIn, true);
    const dst = memU8(s.e, ptr, totalIn), dv = new DataView(dst.buffer, dst.byteOffset, totalIn);
    dv.setUint32(0, headBytes.byteLength, true); dv.setUint32(4, bodyBytes.byteLength, true);
    dst.set(headBytes, 8); if (bodyBytes.byteLength) dst.set(bodyBytes, 8 + headBytes.byteLength);
    currentEnv = env ?? null;
    const finish = (needed) => { if (temp) s.e.blood_free(temp, totalIn); return finishOutput(s, needed >>> 0); };
    if (!useJspi) {
      try { return finish(s.e.moskito_handle(s.app, ptr, totalIn, s.outPtr, s.outCap)); }
      catch (err) { return onErr(s.e, err, temp, totalIn); } finally { currentEnv = null; }
    }
    return s.handleFn(s.app, ptr, totalIn, s.outPtr, s.outCap).then(finish, async (err) => {
      if (options.onAbort) await options.onAbort();
      return onErr(s.e, err, temp, totalIn);
    }).finally(() => { currentEnv = null; });
  }

  async function fetch(request, env) {
    const cl = Number(request.headers.get('content-length'));
    if (Number.isFinite(cl) && cl > maxBody) return problem(413, 'Payload Too Large', `request body exceeds ${maxBody} bytes`);
    let body = EMPTY;
    const m = request.method.toUpperCase();
    if (m !== 'GET' && m !== 'HEAD') {
      const ab = await request.arrayBuffer();
      if (ab.byteLength > maxBody) return problem(413, 'Payload Too Large', `request body exceeds ${maxBody} bytes`);
      if (ab.byteLength) body = new Uint8Array(ab);
    }
    const head = buildHead(request, body.byteLength);
    if (head.byteLength > MAX_HEAD) return problem(431, 'Request Header Fields Too Large', `request headers exceed ${MAX_HEAD} bytes`);
    const res = await dispatchBytes(head, body, env);
    if (!res.frame) return problem(res.status || 500, res.status === 413 ? 'Payload Too Large' : res.status === 431 ? 'Request Header Fields Too Large' : 'Internal Server Error', 'request failed');
    return parseResponse(res.frame);
  }

  return {
    fetch, dispatchBytes, ensureInstance,
    async runMigrate(env) {
      const s = ensureInstance(); if (!s.migrateFn) return 0;
      currentEnv = env ?? null;
      try { const rc = await s.migrateFn(); if (rc < 0) throw new Error(`moskito_migrate failed (${rc})`); return rc; }
      finally { currentEnv = null; }
    },
    stats: () => ({ instantiations, traps, memoryBytes: state ? state.e.memory.buffer.byteLength : 0, inCap: state?.inCap ?? 0, outCap: state?.outCap ?? 0 }),
  };
}

export const createWorker = (wasmModule, options = {}) => ({ fetch: createHandler(wasmModule, options).fetch });

export function createDurableObject(DurableObjectBase, wasmModule, options = {}) {
  return class MoskitoDurableObject extends DurableObjectBase {
    constructor(ctx, env) {
      super(ctx, env);
      this._tail = Promise.resolve(); this._migrated = false; this._bridge = null;
      this._handler = createHandler(wasmModule, {
        ...options, useJspi: true,
        imports: (getE) => {
          this._bridge = createDoSqlBridge(ctx, getE);
          return { ...this._bridge.imports, ...(typeof options.imports === 'function' ? options.imports(getE) : options.imports) };
        },
        onAbort: async () => { if (this._bridge) await this._bridge.abortAll(); },
      });
    }
    fetch(request) {
      const run = async () => {
        if (!this._migrated) {
          this.ctx.storage.sql.exec('PRAGMA foreign_keys = ON');
          try { await this._handler.runMigrate(this.env); } catch (err) { console.error(String(err)); return problem(500, 'Internal Server Error', 'request failed'); }
          this._migrated = true;
        }
        return this._handler.fetch(request, this.env);
      };
      const next = this._tail.then(run, run); this._tail = next.catch(() => {}); return next;
    }
  };
}
