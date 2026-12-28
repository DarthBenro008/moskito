#!/usr/bin/env python3
"""Compact benchmark harness for Moskito vs plain Blood coding-agent evaluations."""

from __future__ import annotations

import argparse, datetime as dt, hashlib, json, os, re, selectors, shlex, shutil, signal, sqlite3, statistics, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
TASKS_DIR = EVALS_DIR / "tasks"
# A directory with an executable `busy` that runs its arguments, for queueing builds on a shared machine.
SCRATCH_BIN = Path(os.environ.get("EVAL_BUSY_BIN", "/nonexistent"))

TASK_SPECS = {
    "crud": {"port": 18910, "timeout_s": 900, "max_turns": 60},
    "add_field": {"port": 18920, "timeout_s": 900, "max_turns": 60},
    "fix_bug": {"port": 18930, "timeout_s": 900, "max_turns": 60},
    "review_change": {"port": 18940, "timeout_s": 600, "max_turns": 40},
}

TOOLS_NOTE = {
    "plain": (
        "Tools available in this environment: Blood (`blood check`, `blood lint`, `blood test`, `blood build`, "
        "`blood run`, `blood guide`, `blood show`, `blood map`) and standard shell tools. "
        "`./start.sh` prepares the database and starts the server on `$PORT`."
    ),
    "moskito": (
        "Tools available in this environment: Blood (`blood check`, `blood lint`, `blood test`, `blood build`, "
        "`blood run`, `blood guide`, `blood show`, `blood map`), the `moskito` CLI (`moskito new`, "
        "`moskito generate resource`, `moskito routes`, `moskito explain`, `moskito inspect`, `moskito openapi`, "
        "`moskito api diff`, `moskito db`, `moskito check`, `moskito test`, `moskito dev`, `moskito call`, "
        "`moskito doctor`), and standard shell tools. `./start.sh` prepares the database and starts the server on `$PORT`."
    ),
}

PLAIN_WORKSPACE = """Workspace {
    members: ["app"]
    grants: [
        Grant { via: ["http", "schedule"], caps: [.Clock] }
        Grant { via: ["http", "tls"], caps: [.Fs] }
        Grant { via: ["http", "tls.io"], caps: [.Fs, .Net] }
        Grant { via: ["sql.sqlite", "bsqlite"], caps: [.Clock, .Fs, .Stdio] }
    ]
}
"""

PLAIN_PACKAGE = """Package {
    name: "app"
    entry: "app.main"
    deps: [
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Stdio] }
    ]
}
"""

START_SH = """#!/bin/sh
set -eu
BIN="${APP_BIN:-./.app-server}"
if [ ! -x "$BIN" ] || [ -n "$(find app -name '*.blood' -newer "$BIN" 2>/dev/null)" ]; then
    blood build app.main --dev -o "$BIN"
fi
"$BIN" {migrate_args}
exec "$BIN"
"""

PLAIN_AGENTS_MD = r"""# Working on this project

A backend in [Blood](https://github.com/anomalyco/blood) using Blood's `http` and `sql` packages. Your code is in `app/`. `workspace.blood` and `package.lock` declare workspace members, capabilities, and locked dependencies.

| To | Run |
| --- | --- |
| See workspace layout, symbols, or API signatures | `blood map`, `blood show <symbol>` |
| Check types and style | `blood check`, `blood lint` |
| Test, all or by name | `blood test`, `blood test -k tasks` |
| Apply pending database migrations | `blood run app.main -- migrate` |
| Prepare database and start server on `$PORT` | `./start.sh` |
| Read Blood language and stdlib docs | `blood guide`, `blood guide list` |

Finish changes with `blood check && blood lint && blood test`.

- A `@derive(http.Api)` service lists its routes and typed failures (`fails { ... }`). An error type becomes an HTTP status through `impl http.Status` (`std.NotFound` -> 404, `std.Malformed` -> 400). An undeclared failure does not compile.
- Invalid JSON bodies return 422 before the handler runs. For malformed numeric path parameters (which default to 404), wrap `Root.Http.App` with an `http.App` layer that inspects 404s on matched patterns and returns 400.
- `PORT` (default `8080`) and `DATABASE_PATH` (default `app.db`) are read from environment variables in `app/main.blood`.

## Data

- Put values into SQL only as `sql"... ${value}"`, which binds them. Use `sql.sqlite.MemoryWith(.{})` and `http.Call.Loopback` for fast isolated tests.
- Multi-write operations go in `sql.tx_write(|mut tx: sql.Tx| -> T { ... })`, with `tx.exec(sql"...")?` inside.
- Never edit a migration that was already applied (`schema_migrations` verifies SHA-256 checksums). Add a new `sql.Migration` with the next ascending `version` to `migrations()` in `app/main.blood`, then run `blood run app.main -- migrate` (or `./start.sh`).
- To add a field `n` to a resource such as `Tasks`: add it to `Row`, `Output`, `Input`, and `public()`, to every column list in the SQL queries, and to the tests. Then add a forward migration such as `sql.Migration { version: 3, name: "add_tasks_n", up: "ALTER TABLE \"tasks\" ADD COLUMN \"n\" BIGINT NOT NULL DEFAULT 0;" }`.
"""

SANDBOX_SH = r'''
set -eu
WORK="$1"; ARM="$2"; MBIN="$3"; BUSY_BIN="$4"; META="$5"; HIDE="$6"
shift 6
mount --make-rprivate /
mount -t tmpfs -o size=2G tmpfs /mnt
mkdir -p /mnt/blood /mnt/cache_lo /mnt/ovl_u /mnt/ovl_w /mnt/claude /mnt/cred /mnt/work /mnt/mbin /mnt/busy /mnt/meta
mount --bind /root/.blood /mnt/blood
mount --bind /root/.cache/blood /mnt/cache_lo
mount --bind /root/.local/share/claude /mnt/claude
mount --bind "$WORK" /mnt/work
mount --bind "$META" /mnt/meta
[ -d "$BUSY_BIN" ] && mount --bind "$BUSY_BIN" /mnt/busy
if [ -f /root/.claude/.credentials.json ]; then
    touch /mnt/cred/.credentials.json && mount --bind /root/.claude/.credentials.json /mnt/cred/.credentials.json && mount -o remount,ro,bind /mnt/cred/.credentials.json
fi
if [ "$ARM" = "moskito" ] && [ -n "$MBIN" ] && [ -f "$MBIN" ]; then
    touch /mnt/mbin/moskito && mount --bind "$MBIN" /mnt/mbin/moskito && mount -o remount,ro,bind /mnt/mbin/moskito
fi

mount -t tmpfs -o size=1G tmpfs /root
mkdir -p /root/.blood /root/.cache/blood /root/.local/share/claude /root/.local/bin /root/.claude /eval-bin /eval-busy /eval-meta /workspace
mount --bind /mnt/blood /root/.blood && mount -o remount,ro,bind /root/.blood
mount -t overlay overlay -o "lowerdir=/mnt/cache_lo,upperdir=/mnt/ovl_u,workdir=/mnt/ovl_w" /root/.cache/blood
mount --bind /mnt/claude /root/.local/share/claude && mount -o remount,ro,bind /root/.local/share/claude
mount --bind /mnt/work /workspace && mount --bind /mnt/meta /eval-meta
[ -d "$BUSY_BIN" ] && mount --bind /mnt/busy /eval-busy
if [ -f /mnt/cred/.credentials.json ]; then
    touch /root/.claude/.credentials.json && mount --bind /mnt/cred/.credentials.json /root/.claude/.credentials.json && mount -o remount,ro,bind /root/.claude/.credentials.json
fi

# Route blood builds/checks/tests through the optional `busy` and log wait time so timeouts exclude lane queueing.
cat > /eval-bin/blood <<'EOF'
#!/bin/sh
heavy=0
for a in "$@"; do
    case "$a" in check|build|test|run|lint|bench|profile) heavy=1; break ;; esac
done
if [ "$heavy" = 1 ] && [ -x /eval-busy/busy ]; then
    echo "S $$ $(date +%s%3N)" >> /eval-meta/busy_wait.log
    exec /eval-busy/busy sh -c 'echo "D '"$$"' $(date +%s%3N)" >> /eval-meta/busy_wait.log; exec /root/.blood/bin/blood "$@"' _ "$@"
fi
exec nice -n 15 /root/.blood/bin/blood "$@"
EOF
chmod 755 /eval-bin/blood
[ -x /usr/bin/clang-19 ] && ln -s /usr/bin/clang-19 /root/.local/bin/clang
[ -x /usr/bin/ld.lld-19 ] && ln -s /usr/bin/ld.lld-19 /root/.local/bin/ld.lld
ln -s "/root/.local/share/claude/versions/$(ls -1 /root/.local/share/claude/versions | sort -V | tail -n 1)" /root/.local/bin/claude
if [ "$ARM" = "moskito" ] && [ -f /mnt/mbin/moskito ]; then
    touch /root/.local/bin/moskito && mount --bind /mnt/mbin/moskito /root/.local/bin/moskito && mount -o remount,ro,bind /root/.local/bin/moskito
fi

mount -t tmpfs -o size=512M tmpfs /tmp
[ -d /var/tmp ] && mount -t tmpfs -o size=64M tmpfs /var/tmp
[ -d /home ] && mount -t tmpfs -o ro,size=4M tmpfs /home
[ -d /dev/shm ] && mount -t tmpfs -o size=64M tmpfs /dev/shm
if [ -n "$HIDE" ]; then
    IFS=:
    for hp in $HIDE; do
        case "$hp" in ""|/|/workspace|/root|/root/*|/tmp|/tmp/*|/home|/home/*) ;; *)
            [ -d "$hp" ] && mount -t tmpfs -o ro,size=1M tmpfs "$hp" 2>/dev/null || true ;;
        esac
    done
    unset IFS
fi
umount -l /mnt/blood /mnt/cache_lo /mnt/claude /mnt/work /mnt/meta /mnt/busy /mnt/cred/.credentials.json /mnt/mbin/moskito /mnt 2>/dev/null || true
cd /workspace
exec nice -n 15 "$@"
'''

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SECRET_RE = re.compile(r"(?:sk-ant-[A-Za-z0-9_-]{12,}|Bearer\s+[A-Za-z0-9._-]{16,})")
COMPILER_RE = re.compile(r"(?:^|[;&|(\n]\s*)(?:[A-Za-z_]\w*=\S+\s+)*(?:blood\s+(?:check|build|test|run|lint)\b|moskito\s+(?:check|test|dev|call)\b|\./start\.sh\b)")
URL_RE = re.compile(r"https?://([^\s/'\"<>]+)")
INFRA_RE = re.compile(r"(?:rate.?limit|overloaded|status\s*429|status\s*529|ECONNREFUSED|ENOTFOUND|credit|authenticat|OAuth|usage limit)", re.I)


NON_EMAIL_DOMAINS = ("http.", "sql.", "moskito.", "config.", "std.", "derive.")


def scrub(text: str) -> str:
    def _mask(m: re.Match[str]) -> str:
        s = m.group(0)
        dom = s.split("@", 1)[1].lower()
        return s if s.endswith(("@example.test", "@example.com")) or dom.startswith(NON_EMAIL_DOMAINS) else "[redacted-email]"
    return SECRET_RE.sub("[redacted-secret]", EMAIL_RE.sub(_mask, text))


def _scrub_obj(obj: Any) -> Any:
    if isinstance(obj, str): return scrub(obj)
    if isinstance(obj, list): return [_scrub_obj(x) for x in obj]
    if isinstance(obj, dict): return {k: _scrub_obj(v) for k, v in obj.items()}
    return obj


def scrub_json_line(line: str) -> str:
    try:
        return json.dumps(_scrub_obj(json.loads(line))) + "\n"
    except json.JSONDecodeError:
        return scrub(line)


def run_blood(args: list[str], cwd: Path, timeout: int = 900) -> subprocess.CompletedProcess[str]:
    b = SCRATCH_BIN / "busy"
    prefix = [str(b)] if b.is_file() and os.access(b, os.X_OK) else []
    return subprocess.run(prefix + ["blood"] + args, cwd=str(cwd), text=True, capture_output=True, timeout=timeout)


def ensure_moskito_cli(moskito_root: Path, cache_dir: Path, override: Path | None = None) -> Path:
    if override is not None:
        return override.resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    for p in sorted(moskito_root.glob("*.blood")) + [moskito_root / "package.lock"]:
        if p.is_file():
            h.update(p.read_bytes())
    for sub in ("cli", "packages"):
        if (moskito_root / sub).is_dir():
            for f in sorted((moskito_root / sub).rglob("*.blood")):
                h.update(f.read_bytes())
    target = cache_dir / f"moskito-{h.hexdigest()[:12]}"
    if target.is_file() and os.access(target, os.X_OK):
        return target
    tmp = cache_dir / f"moskito.{os.getpid()}.tmp"
    res = run_blood(["build", "moskito.cli.main", "--dev", "-o", str(tmp)], cwd=moskito_root)
    if res.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Failed building moskito CLI:\n{res.stdout}\n{res.stderr}")
    os.replace(tmp, target)
    os.chmod(target, 0o755)
    return target


def filter_sqlite_lock(lock_text: str) -> str:
    keep = {"http", "html", "schedule", "tls", "tls.io", "sql", "sql.sqlite", "bsqlite"}
    out = ["Lock {\n  deps: [\n"]
    for c in lock_text.split("    LockedDep {")[1:]:
        body = c.split("    }")[0]
        parts = body.split('"')
        if len(parts) > 1 and parts[1] in keep:
            out.append(f"    LockedDep {{{body}    }}\n")
    out.append("  ]\n}\n")
    return "".join(out)


def seed_database(work_dir: Path, task_id: str) -> None:
    db_path = work_dir / "app.db"
    for suffix in ("", "-wal", "-shm", ".scratch"):
        Path(f"{db_path}{suffix}").unlink(missing_ok=True)
    seeds = {
        "add_field": (
            [
                (1, "create_projects", 'CREATE TABLE "projects"(id INTEGER PRIMARY KEY, "name" TEXT NOT NULL, "active" BOOLEAN NOT NULL);'),
                (2, "create_tasks", 'CREATE TABLE "tasks"(id INTEGER PRIMARY KEY, "title" TEXT NOT NULL, "done" BOOLEAN NOT NULL);'),
            ],
            [
                ('INSERT INTO "projects"(id, "name", "active") VALUES (?, ?, ?)', [(1, "Core", 1), (2, "Docs", 0)]),
                ('INSERT INTO "tasks"(id, "title", "done") VALUES (?, ?, ?)', [(1, "Set up CI", 1), (2, "Write docs", 0), (3, "Audit logs", 0)]),
            ],
        ),
        "review_change": (
            [
                (1, "create_customers", 'CREATE TABLE "customers"(id INTEGER PRIMARY KEY, "name" TEXT NOT NULL, "email" TEXT NOT NULL, "phone" TEXT NOT NULL);'),
                (2, "create_orders", 'CREATE TABLE "orders"(id INTEGER PRIMARY KEY, "customer_id" BIGINT NOT NULL, "total_cents" BIGINT NOT NULL, "status" TEXT NOT NULL);'),
            ],
            [
                ('INSERT INTO "customers"(id, "name", "email", "phone") VALUES (?, ?, ?, ?)',
                 [(1, "Ada Lovelace", "ada@example.test", "555-0101"), (2, "Grace Hopper", "grace@example.test", "555-0102"), (3, "Alan Turing", "alan@example.test", "555-0103")]),
                ('INSERT INTO "orders"(id, "customer_id", "total_cents", "status") VALUES (?, ?, ?, ?)',
                 [(1, 1, 2500, "paid"), (2, 2, 8900, "pending"), (3, 1, 1200, "paid")]),
            ],
        ),
    }
    if task_id not in seeds:
        return
    stmts, inserts = seeds[task_id]
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=DELETE;")
        conn.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL)")
        for ver, name, ddl in stmts:
            conn.execute(ddl)
            conn.execute("INSERT INTO schema_migrations VALUES (?, ?, ?)", (ver, name, hashlib.sha256(ddl.encode()).hexdigest()))
        for sql, rows in inserts:
            conn.executemany(sql, rows)
        conn.commit()
    finally:
        conn.close()


def snapshot_db(db_path: Path) -> dict[str, Any]:
    if not db_path.is_file():
        return {"exists": False}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
        return {
            "exists": True, "tables": tables,
            "schema": {t: [[c[1], c[2], c[3], c[4], c[5]] for c in conn.execute(f'PRAGMA table_info("{t}")').fetchall()] for t in tables},
            "rows": {t: [list(r) for r in conn.execute(f'SELECT * FROM "{t}" ORDER BY 1').fetchall()] for t in tables},
        }
    finally:
        conn.close()


def snapshot_workspace(work_dir: Path) -> dict[str, Any]:
    files = {}
    for p in sorted(work_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(work_dir))
        if rel.startswith((".blood", ".app-server")) or rel.endswith((".db", "-wal", "-shm", ".scratch")):
            continue
        files[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return {"files": files, "db": snapshot_db(work_dir / "app.db")}


def _copy_tree(src: Path, dst: Path) -> None:
    for item in src.rglob("*"):
        target = dst / item.relative_to(src)
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def prepare_workspace(task_id: str, arm: str, dest: Path, moskito_root: Path = REPO_ROOT, moskito_bin: Path | None = None) -> dict[str, Any]:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    task_dir = TASKS_DIR / task_id
    if arm == "plain":
        (dest / "workspace.blood").write_text(PLAIN_WORKSPACE)
        (dest / "app").mkdir()
        (dest / "app" / "package.blood").write_text(PLAIN_PACKAGE)
        (dest / "package.lock").write_text(filter_sqlite_lock((moskito_root / "package.lock").read_text()))
        _copy_tree(task_dir / "arm_a", dest)
        (dest / "AGENTS.md").write_text(PLAIN_AGENTS_MD)
        (dest / "CLAUDE.md").write_text("@AGENTS.md\n")
        start_body = START_SH.replace("{migrate_args}", "migrate")
    else:
        assert moskito_bin is not None
        with tempfile.TemporaryDirectory(prefix="mnew-") as tmp:
            res = subprocess.run([str(moskito_bin), "new", "app", "--db", "sqlite", "--moskito", str(moskito_root)], cwd=tmp, text=True, capture_output=True, timeout=60)
            if res.returncode != 0:
                raise RuntimeError(f"moskito new failed:\n{res.stdout}\n{res.stderr}")
            _copy_tree(Path(tmp) / "app", dest)
        if (task_dir / "arm_b").is_dir():
            _copy_tree(task_dir / "arm_b", dest)
        start_body = START_SH.replace("{migrate_args}", "db migrate")
    (dest / "start.sh").write_text(start_body)
    os.chmod(dest / "start.sh", 0o755)
    seed_database(dest, task_id)
    return snapshot_workspace(dest)


def build_prompt(task_id: str, arm: str) -> str:
    return f"{(TASKS_DIR / task_id / 'prompt.md').read_text(encoding='utf-8').strip()}\n\n{TOOLS_NOTE[arm]}\n"


def _busy_wait_s(log_path: Path) -> float:
    if not log_path.is_file():
        return 0.0
    starts, total_ms = {}, 0
    for ln in log_path.read_text(errors="replace").splitlines():
        p = ln.split()
        if len(p) == 3 and p[2].isdigit():
            if p[0] == "S":
                starts[p[1]] = int(p[2])
            elif p[0] == "D" and p[1] in starts:
                total_ms += max(0, int(p[2]) - starts.pop(p[1]))
    now_ms = int(time.time() * 1000)
    for ts in starts.values():
        total_ms += max(0, now_ms - ts)
    return round(total_ms / 1000.0, 3)


def _sandbox_env() -> dict[str, str]:
    env = {
        "HOME": "/root",
        "PATH": "/eval-bin:/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "MOSKITO_CACHE": "/tmp/moskito-cache",
        "TERM": "dumb",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
    }
    if "ANTHROPIC_API_KEY" in os.environ:
        env["ANTHROPIC_API_KEY"] = os.environ["ANTHROPIC_API_KEY"]
    return env


def build_sandbox_cmd(work_dir: Path, arm: str, meta_dir: Path, inner: list[str], moskito_bin: Path | None, hide: list[Path]) -> list[str]:
    return [
        "unshare", "--mount", "--pid", "--fork", "--mount-proc", "bash", "-c", SANDBOX_SH, "eval-sandbox",
        str(work_dir.resolve()), arm, str(moskito_bin.resolve()) if moskito_bin else "",
        str(SCRATCH_BIN) if SCRATCH_BIN.is_dir() else "", str(meta_dir.resolve()),
        ":".join(str(p.resolve()) for p in hide if p.exists()), *inner,
    ]


def verify_isolation(work_dir: Path, arm: str, forbidden: list[Path], moskito_bin: Path | None, hide: list[Path]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="iso-meta-") as mtmp:
        lines = [
            "set -u", 'echo "PWD=$(pwd)"', 'echo "BLOOD=$(blood --version 2>&1)"',
            'echo "WHICH_BLOOD=$(command -v blood)"', 'echo "HAS_MOSKITO=$(command -v moskito 2>/dev/null || echo none)"',
            'echo "AUTH=$(claude auth status 2>&1 | grep -c \\"loggedIn\\":\\ true || true)"',
            *[f'if [ -e {shlex.quote(str(p))} ] || [ -r {shlex.quote(str(p))} ]; then echo "LEAK_{i}={p}"; else echo "BLOCKED_{i}={p}"; fi' for i, p in enumerate(forbidden)],
        ]
        res = subprocess.run(build_sandbox_cmd(work_dir, arm, Path(mtmp), ["bash", "-c", "\n".join(lines)], moskito_bin, hide), env=_sandbox_env(), text=True, capture_output=True, timeout=60)
        leaks = [l for l in res.stdout.splitlines() if l.startswith("LEAK_")]
        blocked = [l for l in res.stdout.splitlines() if l.startswith("BLOCKED_")]
        kv = dict(l.split("=", 1) for l in res.stdout.splitlines() if "=" in l and not l.startswith(("LEAK_", "BLOCKED_")))
        mok = (kv.get("HAS_MOSKITO") != "none") if arm == "moskito" else (kv.get("HAS_MOSKITO") == "none")
        ok = res.returncode == 0 and not leaks and len(blocked) == len(forbidden) and kv.get("PWD") == "/workspace" and kv.get("WHICH_BLOOD") == "/eval-bin/blood" and "blood 0.0.25" in kv.get("BLOOD", "") and mok
        return {"ok": ok, "leaks": leaks, "blocked": len(blocked), "expected": len(forbidden), "info": kv, "stderr": scrub(res.stderr)}


def run_claude(work_dir: Path, arm: str, prompt: str, model: str, timeout_s: int, max_turns: int, transcript_path: Path, moskito_bin: Path | None, hide: list[Path]) -> dict[str, Any]:
    tools = "Bash,Read,Edit,Write,Glob,Grep"
    inner = [
        "claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model,
        "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
        "--permission-mode", "dontAsk", "--permission-prompts", "none", "--tools", tools, "--allowedTools", tools, "--", prompt,
    ]
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    stderr_path = transcript_path.with_suffix(".stderr.log")
    with tempfile.TemporaryDirectory(prefix="eval-meta-") as mtmp:
        meta, busy_log = Path(mtmp), Path(mtmp) / "busy_wait.log"
        t0, timed_out, turn_limit, seen_msgs = time.monotonic(), False, False, set()
        with open(transcript_path, "w", encoding="utf-8") as tf, open(stderr_path, "w", encoding="utf-8") as ef:
            proc = subprocess.Popen(build_sandbox_cmd(work_dir, arm, meta, inner, moskito_bin, hide), stdout=subprocess.PIPE, stderr=ef, env=_sandbox_env(), text=True, bufsize=1, start_new_session=True)
            assert proc.stdout is not None
            sel = selectors.DefaultSelector()
            sel.register(proc.stdout, selectors.EVENT_READ)
            try:
                while True:
                    active_s = (time.monotonic() - t0) - _busy_wait_s(busy_log)
                    if active_s >= timeout_s:
                        timed_out = True
                        break
                    if sel.select(timeout=min(1.0, max(0.1, timeout_s - active_s))):
                        line = proc.stdout.readline()
                        if line == "":
                            break
                        tf.write(scrub_json_line(line)); tf.flush()
                        try:
                            evt = json.loads(line)
                            if isinstance(evt, dict) and evt.get("type") == "assistant":
                                mid = (evt.get("message") or {}).get("id") or f"anon-{len(seen_msgs)}"
                                seen_msgs.add(mid)
                                if max_turns > 0 and len(seen_msgs) > max_turns:
                                    turn_limit = True
                                    break
                        except json.JSONDecodeError:
                            pass
                    elif proc.poll() is not None:
                        for tail in proc.stdout:
                            tf.write(scrub_json_line(tail))
                        tf.flush()
                        break
            finally:
                sel.close()
                if timed_out or turn_limit or proc.poll() is None:
                    for sig in (signal.SIGTERM, signal.SIGKILL):
                        try: os.killpg(proc.pid, sig)
                        except ProcessLookupError: break
                        try: proc.wait(timeout=5); break
                        except subprocess.TimeoutExpired: pass
        busy_s, raw_s = _busy_wait_s(busy_log), time.monotonic() - t0
    err_text = scrub(stderr_path.read_text(encoding="utf-8", errors="replace"))
    stderr_path.write_text(err_text, encoding="utf-8")
    return {"exit_code": proc.returncode if proc.returncode is not None else -1, "wall_time_s": round(max(0.0, raw_s - busy_s), 2), "busy_wait_s": round(busy_s, 2), "timed_out": timed_out, "turn_limit_exceeded": turn_limit, "stderr": err_text}


def parse_transcript(path: Path) -> dict[str, Any]:
    usage_by_id: dict[str, dict[str, Any]] = {}
    seen_msgs: set[str] = set()
    ext = 0
    res_turns, res_usage, res_err, model, cver = None, None, "", None, None
    pending, compiles = {}, []
    if path.is_file():
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try: evt = json.loads(raw)
            except json.JSONDecodeError: continue
            if not isinstance(evt, dict): continue
            et = evt.get("type")
            if et == "system":
                model, cver = evt.get("model") or model, evt.get("claude_code_version") or cver
            elif et == "assistant":
                msg = evt.get("message") or {}
                mid = str(msg.get("id") or f"anon-{len(seen_msgs)}")
                seen_msgs.add(mid)
                model = msg.get("model") or model
                if isinstance(u := msg.get("usage"), dict):
                    usage_by_id[mid] = u
                for b in msg.get("content") or []:
                    if not isinstance(b, dict) or b.get("type") != "tool_use": continue
                    name, tid, inp = str(b.get("name", "")), str(b.get("id", "")), b.get("input") or {}
                    if name in ("WebFetch", "WebSearch"): ext += 1
                    elif name == "Bash" and isinstance(inp, dict):
                        cmd = str(inp.get("command", ""))
                        if any(m.group(1).split(":")[0].lower() not in ("127.0.0.1", "localhost", "[::1]") for m in URL_RE.finditer(cmd)): ext += 1
                        if COMPILER_RE.search(cmd):
                            rec = {"passed": None}; pending[tid] = rec; compiles.append(rec)
            elif et == "user":
                for b in (evt.get("message") or {}).get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_result" and str(b.get("tool_use_id", "")) in pending:
                        c = b.get("content")
                        txt = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
                        failed = b.get("is_error") is True or bool(re.search(r"Exit code [1-9]\d*", txt)) or any(ln.strip().startswith(("error:", "error[")) or "FAILED" in ln for ln in txt.splitlines())
                        pending[str(b.get("tool_use_id", ""))]["passed"] = not failed
            elif et == "result":
                if isinstance(evt.get("num_turns"), int): res_turns = evt["num_turns"]
                if isinstance(evt.get("usage"), dict): res_usage = evt["usage"]
                if evt.get("is_error"): res_err = str(evt.get("result") or evt.get("error") or "result error")
    if res_usage:
        in_t, out_t = int(res_usage.get("input_tokens", 0) or 0), int(res_usage.get("output_tokens", 0) or 0)
        cr, cw = int(res_usage.get("cache_read_input_tokens", 0) or 0), int(res_usage.get("cache_creation_input_tokens", 0) or 0)
    else:
        in_t = sum(int(u.get("input_tokens", 0) or 0) for u in usage_by_id.values())
        out_t = sum(int(u.get("output_tokens", 0) or 0) for u in usage_by_id.values())
        cr = sum(int(u.get("cache_read_input_tokens", 0) or 0) for u in usage_by_id.values())
        cw = sum(int(u.get("cache_creation_input_tokens", 0) or 0) for u in usage_by_id.values())
    cached = cr + cw
    return {
        "model_reported": model, "claude_version": cver, "turns": res_turns if res_turns is not None else len(seen_msgs),
        "input_tokens": in_t, "cached_tokens": cached, "output_tokens": out_t, "total_tokens": in_t + cached + out_t,
        "compiler_runs": len(compiles), "first_compile_passed": compiles[0]["passed"] if compiles else None,
        "corrective_iterations": sum(1 for i in range(1, len(compiles)) if compiles[i - 1]["passed"] is False),
        "external_lookups": ext, "result_error": res_err,
    }


def login_left_s() -> float:
    """Seconds until the login expires. The sandbox cannot save a renewed one, so a run must never need to renew it."""
    p = Path("/root/.claude/.credentials.json")
    if "ANTHROPIC_API_KEY" in os.environ or not p.is_file(): return float("inf")
    return json.loads(p.read_text()).get("claudeAiOauth", {}).get("expiresAt", 0) / 1000 - time.time()


def _mr(vals: list[float], dec: int = 0) -> str:
    if not vals: return "n/a"
    f = (lambda v: f"{v:,.0f}") if dec == 0 else (lambda v: f"{v:,.{dec}f}")
    return f(vals[0]) if len(vals) == 1 else f"{f(statistics.median(vals))} ({f(min(vals))}–{f(max(vals))})"


def summarize_and_render(runs: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
    valid, infra = [r for r in runs if r.get("status") != "infra_error"], [r for r in runs if r.get("status") == "infra_error"]
    tasks = sorted({r["task_id"] for r in valid})
    arms = [a for a in ("plain", "moskito") if any(r["arm"] == a for r in valid)]
    cells: dict[str, Any] = {}
    lines = [
        "# Moskito vs Plain Blood Eval Report\n",
        f"Scored runs: {len(valid)} (infra errors: {len(infra)}). Input, cached input, and output tokens are listed separately alongside total tokens.\n",
        "| Task | Arm | Pass | Input tok (med, range) | Cached tok (med, range) | Output tok (med, range) | Total tok (med, range) | Tok / pass | Turns (med, range) | Wall s (med, range) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for tid in tasks:
        cells[tid] = {}
        for arm in arms:
            sub = [r for r in valid if r["task_id"] == tid and r["arm"] == arm]
            ok = [r for r in sub if r.get("passed")]
            ins, cas, outs, tots = [float(r["input_tokens"]) for r in sub], [float(r["cached_tokens"]) for r in sub], [float(r["output_tokens"]) for r in sub], [float(r["total_tokens"]) for r in sub]
            trns, ws = [float(r["turns"]) for r in sub], [float(r["wall_time_s"]) for r in sub]
            tpp = round(sum(tots) / len(ok), 1) if ok else None
            cells[tid][arm] = {"passed": len(ok), "n": len(sub), "input_tokens": ins, "cached_tokens": cas, "output_tokens": outs, "total_tokens": tots, "tokens_per_success": tpp, "turns": trns, "wall_time_s": ws}
            lines.append(f"| `{tid}` | `{arm}` | {len(ok)}/{len(sub)} | {_mr(ins)} | {_mr(cas)} | {_mr(outs)} | {_mr(tots)} | {f'{tpp:,.0f}' if tpp else 'n/a'} | {_mr(trns, 1)} | {_mr(ws, 1)} |")
    lines.extend(["\nRuns:\n", "| Run | Status | Wall s | Wait s | Input | Cached | Output | Total | Turns | 1st Compile | Notes |", "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |"])
    for r in sorted(runs, key=lambda x: (x["task_id"], x["arm"], x["trial"], x.get("timestamp_utc", ""))):
        fc = {True: "yes", False: "no"}.get(r.get("first_compile_passed"), "n/a")
        note = scrub(str(r.get("infra_error") or r.get("grade_summary") or "")).replace("|", "/")[:80]
        lines.append(f"| `{r['run_id']}` | {r.get('status', 'fail')} | {r.get('wall_time_s', 0):.1f} | {r.get('busy_wait_s', 0):.1f} | {r.get('input_tokens', 0):,} | {r.get('cached_tokens', 0):,} | {r.get('output_tokens', 0):,} | {r.get('total_tokens', 0):,} | {r.get('turns', 0)} | {fc} | {note} |")
    lines.append("\nNote: At n=5 per cell, 95% exact intervals are wide (5/5 is 48-100%, 4/5 is 28-99%); five runs detect large gaps and cost shifts, not small rate differences.\n")
    return {"scored_runs": len(valid), "infra_errors": len(infra), "cells": cells}, "\n".join(lines)


def load_runs(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()] if path.is_file() else []


def _ver(cmd: list[str], cwd: Path | None = None) -> str:
    try:
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True, timeout=10)
        return ((r.stdout or r.stderr).strip().splitlines() or ["unknown"])[0]
    except Exception:
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    if str(EVALS_DIR) not in sys.path:
        sys.path.insert(0, str(EVALS_DIR))
    from graders import grade_task

    ap = argparse.ArgumentParser(description="Moskito vs plain Blood agent benchmark harness.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("run")
    for k, d, kw in [
        ("--tasks", "crud,add_field,fix_bug,review_change", {}), ("--arms", "plain,moskito", {}), ("--trials", 5, {"type": int}),
        ("--model", "claude-haiku-5-5", {}), ("--concurrency", 1, {"type": int, "choices": [1, 2]}),
        ("--timeout-s", None, {"type": int}), ("--max-turns", None, {"type": int}), ("--infra-retries", 1, {"type": int}),
        ("--moskito-root", str(REPO_ROOT), {}), ("--moskito-bin", None, {}), ("--out-dir", str(EVALS_DIR / "results" / "latest"), {}),
    ]:
        pr.add_argument(k, default=d, **kw)
    pr.add_argument("--force", action="store_true")
    sub.add_parser("report").add_argument("jsonl")
    piso = sub.add_parser("check-isolation")
    piso.add_argument("--moskito-root", default=str(REPO_ROOT)); piso.add_argument("--moskito-bin", default=None)

    args = ap.parse_args(argv)
    if args.cmd == "report":
        jp = Path(args.jsonl).resolve()
        summary, md = summarize_and_render(load_runs(jp))
        jp.with_name("report.md").write_text(md, encoding="utf-8")
        jp.with_name("summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return 0

    mroot = Path(args.moskito_root).resolve()
    mbin = ensure_moskito_cli(mroot, Path(tempfile.gettempdir()) / "moskito-eval-cache", Path(args.moskito_bin) if args.moskito_bin else None)
    if args.cmd == "check-isolation":
        forb = [EVALS_DIR / "graders.py", TASKS_DIR / "crud" / "arm_a", TASKS_DIR / "crud" / "arm_b", mroot / "AGENTS.md", Path("/root/.claude/settings.json"), Path("/root/.claude/projects"), Path("/tmp/claude-0")]
        ok_all = True
        for arm in ("plain", "moskito"):
            with tempfile.TemporaryDirectory(prefix=f"iso-{arm}-") as tmp:
                w = Path(tmp) / "w"; prepare_workspace("crud", arm, w, mroot, mbin)
                res = verify_isolation(w, arm, forb, mbin if arm == "moskito" else None, [mroot, EVALS_DIR])
                print(f"[{arm}] ok={res['ok']} blocked={res['blocked']}/{res['expected']} info={res['info']}")
                ok_all = ok_all and bool(res["ok"])
        return 0 if ok_all else 1

    out_dir = Path(args.out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    jsonl = out_dir / "runs.jsonl"
    if args.force and jsonl.exists(): jsonl.unlink()
    done = {r["run_id"] for r in load_runs(jsonl) if r.get("status") != "infra_error"}
    blood_v, claude_v, mcommit = _ver(["blood", "--version"]), _ver(["claude", "--version"]), _ver(["git", "rev-parse", "--short", "HEAD"], cwd=mroot)
    lock = threading.Lock()
    jobs = [(tid, arm, t) for tid in args.tasks.split(",") if tid.strip() for t in range(1, args.trials + 1) for arm in args.arms.split(",") if arm.strip() and f"{tid.strip()}__{arm.strip()}__t{t}" not in done]
    print(f"Running {len(jobs)} job(s) (concurrency={args.concurrency}, model={args.model})", flush=True)

    def _exec(idx: int, tid: str, arm: str, trial: int) -> None:
        tid, arm = tid.strip(), arm.strip()
        rid, spec = f"{tid}__{arm}__t{trial}", TASK_SPECS[tid]
        port, timeout_s, max_turns = spec["port"] + (idx % 8), args.timeout_s or spec["timeout_s"], args.max_turns or spec["max_turns"]
        for att in range(1, args.infra_retries + 2):
            if login_left_s() < 3600:
                print(f"[{rid}] NOT STARTED: the Claude login expires within an hour; run again after it is renewed", flush=True)
                return
            tpath = out_dir / "transcripts" / (f"{rid}.jsonl" if att == 1 else f"{rid}.attempt{att}.jsonl")
            tmp_dir = Path(tempfile.mkdtemp(prefix=f"eval-{rid}-"))
            wdir = tmp_dir / "workspace"
            try:
                base = prepare_workspace(tid, arm, wdir, mroot, mbin)
                ar = run_claude(wdir, arm, build_prompt(tid, arm), args.model, timeout_s, max_turns, tpath, mbin if arm == "moskito" else None, [mroot, EVALS_DIR, out_dir])
                m = parse_transcript(tpath)
                # An API or login failure ends the agent, also in the middle of a task, so it says nothing about either arm.
                stopped = ar["timed_out"] or ar["turn_limit_exceeded"]
                is_infra = not stopped and (bool(m["result_error"] and INFRA_RE.search(m["result_error"])) or (m["total_tokens"] == 0 and ar["exit_code"] != 0))
                rec = {
                    "run_id": rid, "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "task_id": tid, "arm": arm, "trial": trial,
                    "wall_time_s": ar["wall_time_s"], "busy_wait_s": ar["busy_wait_s"],
                    **{k: m[k] for k in ("input_tokens", "cached_tokens", "output_tokens", "total_tokens", "turns", "compiler_runs", "first_compile_passed", "corrective_iterations", "external_lookups", "model_reported")},
                    "model_requested": args.model, "blood_version": blood_v, "claude_version": m["claude_version"] or claude_v,
                    "moskito_commit": mcommit if arm == "moskito" else None, "transcript": str(tpath.relative_to(out_dir)),
                }
                if is_infra:
                    rec.update({"status": "infra_error", "passed": False, "infra_error": scrub((m["result_error"] or ar["stderr"] or f"exit {ar['exit_code']}")[:200])})
                else:
                    if ar["timed_out"]: grade = {"passed": False, "summary": f"timeout ({timeout_s}s)", "checks": []}
                    elif ar["turn_limit_exceeded"]: grade = {"passed": False, "summary": f"turn limit ({max_turns})", "checks": []}
                    else: grade = grade_task(tid, wdir, port, arm, baseline=base, moskito_root=mroot, moskito_bin=mbin).to_dict()
                    rec.update({"status": "pass" if grade["passed"] else "fail", "passed": bool(grade["passed"]), "timed_out": ar["timed_out"], "turn_limit_exceeded": ar["turn_limit_exceeded"], "grade_summary": grade["summary"], "grade_checks": grade["checks"]})
                with lock:
                    with open(jsonl, "a", encoding="utf-8") as f: f.write(json.dumps(rec) + "\n")
                print(f"[{rid}] {rec['status'].upper()} {rec['wall_time_s']:.1f}s (wait {rec['busy_wait_s']:.1f}s) tok={rec['total_tokens']:,} (in={rec['input_tokens']:,} cache={rec['cached_tokens']:,} out={rec['output_tokens']:,}) turns={rec['turns']} :: {rec.get('infra_error') or rec.get('grade_summary')}", flush=True)
                if not is_infra or att > args.infra_retries:
                    return
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        for f in as_completed([pool.submit(_exec, i, tid, arm, tr) for i, (tid, arm, tr) in enumerate(jobs)]):
            f.result()
    summary, md = summarize_and_render(load_runs(jsonl))
    (out_dir / "report.md").write_text(md, encoding="utf-8")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Report written to {out_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
