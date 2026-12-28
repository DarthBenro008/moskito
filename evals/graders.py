"""Hidden black-box graders for all five benchmark tasks (using ./start.sh and HTTP)."""

from __future__ import annotations

from dataclasses import dataclass, field
import http.client
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from harness import REPO_ROOT, _busy_bin, prepare_workspace, run_blood, seed_database, snapshot_db, snapshot_workspace


@dataclass
class GradeResult:
    passed: bool = False
    checks: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""

    def add(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append({"name": name, "ok": ok, "detail": detail})
        return ok

    def finalize(self) -> "GradeResult":
        self.passed = bool(self.checks) and all(c["ok"] for c in self.checks)
        bad = [c["name"] for c in self.checks if not c["ok"]]
        self.summary = "all checks passed" if self.passed else f"failed: {', '.join(bad)}"
        return self

    def to_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "summary": self.summary, "checks": self.checks}


def http_req(port: int, method: str, path: str, body: str | dict[str, Any] | None = None) -> tuple[int, str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        headers, payload = {}, None
        if isinstance(body, dict):
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif isinstance(body, str):
            payload = body.encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=payload, headers=headers)
        r = conn.getresponse()
        return r.status, r.read().decode("utf-8", errors="replace")
    finally:
        conn.close()


def _j(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


class StartShServer:
    """Starts a project strictly via ./start.sh on PORT (with busy-wrapped blood on PATH)."""

    def __init__(self, work_dir: Path, port: int):
        self.work_dir = work_dir
        self.port = port
        self.proc: subprocess.Popen[str] | None = None
        self._wrap_dir = Path(tempfile.mkdtemp(prefix="grader-bin-"))
        self._err = self._wrap_dir / "server.err"
        # Wrap blood through the optional `busy` so start.sh builds stay polite on shared cores.
        busy = _busy_bin()
        real_blood = shutil.which("blood") or "/root/.blood/bin/blood"
        w = self._wrap_dir / "blood"
        if busy is not None:
            w.write_text(f'#!/bin/sh\nexec "{busy}" "{real_blood}" "$@"\n')
        else:
            w.write_text(f'#!/bin/sh\nexec nice -n 15 "{real_blood}" "$@"\n')
        os.chmod(w, 0o755)

    def start(self, wait_s: float = 600.0) -> None:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", self.port))
            except OSError as exc:
                raise RuntimeError(f"port {self.port} already in use before start.sh: {exc}") from exc
        env = os.environ.copy()
        env["PORT"] = str(self.port)
        env["PATH"] = f"{self._wrap_dir}:{env.get('PATH', '')}"
        fh = open(self._err, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            ["./start.sh"], cwd=str(self.work_dir), env=env,
            stdout=subprocess.DEVNULL, stderr=fh, text=True, start_new_session=True,
        )
        fh.close()
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"start.sh exited ({self.proc.returncode}): {self._err.read_text(errors='replace')[:400]}")
            try:
                if http_req(self.port, "GET", "/")[0] > 0:
                    return
            except OSError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError(f"start.sh did not bind 127.0.0.1:{self.port} within {wait_s}s")

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.poll() is None:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(self.proc.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    self.proc.wait(timeout=5)
                    break
                except subprocess.TimeoutExpired:
                    pass
        self.proc = None

    def close(self) -> None:
        self.stop()
        shutil.rmtree(self._wrap_dir, ignore_errors=True)


def _clear_db(work_dir: Path) -> None:
    for name in ("app.db", "app.db-wal", "app.db-shm", "app.db.scratch"):
        (work_dir / name).unlink(missing_ok=True)


def _db_count(db_path: Path, table: str) -> int:
    if not db_path.is_file():
        return -1
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        return int(conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0])
    except sqlite3.Error:
        return -1
    finally:
        conn.close()


def _copy_for_grade(work_dir: Path, dst: Path) -> None:
    shutil.copytree(work_dir, dst, ignore=shutil.ignore_patterns(".app-server", "*.db", "*.db-*"))


def grade_crud(work_dir: Path, port: int) -> GradeResult:
    res = GradeResult()
    tst = run_blood(["test"], cwd=work_dir)
    if not res.add("blood_test", tst.returncode == 0, (tst.stdout + tst.stderr)[:300]):
        return res.finalize()
    with tempfile.TemporaryDirectory(prefix="g-crud-") as tmp:
        run_dir = Path(tmp) / "app"
        _copy_for_grade(work_dir, run_dir)
        _clear_db(run_dir)
        srv = StartShServer(run_dir, port)
        try:
            srv.start()
            st, b = http_req(port, "GET", "/")
            res.add("health", st == 200 and b.strip() == "ok", f"{st} {b!r}")
            st, b = http_req(port, "GET", "/books")
            res.add("list_empty", st == 200 and _j(b) == [], f"{st} {b!r}")

            s_mal = http_req(port, "POST", "/books", '{"title":')[0]
            s_typ = http_req(port, "POST", "/books", {"title": 1, "author": "A", "pages": 10, "available": True})[0]
            s_mis = http_req(port, "POST", "/books", {"title": "Only"})[0]
            res.add("schema_422", s_mal == 422 and s_typ == 422 and s_mis == 422, f"{s_mal}/{s_typ}/{s_mis}")

            dvals = [
                http_req(port, "POST", "/books", {"title": "", "author": "A", "pages": 10, "available": True})[0],
                http_req(port, "POST", "/books", {"title": "T", "author": "", "pages": 10, "available": True})[0],
                http_req(port, "POST", "/books", {"title": "T", "author": "A", "pages": 0, "available": True})[0],
                http_req(port, "POST", "/books", {"title": "T", "author": "A", "pages": -3, "available": True})[0],
            ]
            res.add("domain_validation", all(s in (400, 422) for s in dvals), str(dvals))
            res.add("invalid_no_mutation", _j(http_req(port, "GET", "/books")[1]) == [])

            p_id, p_q, p_404 = http_req(port, "GET", "/books/abc")[0], http_req(port, "GET", "/books?after=abc")[0], http_req(port, "GET", "/books/99999")[0]
            res.add("param_errors", p_id == 400 and p_q == 400 and p_404 == 404, f"{p_id}/{p_q}/{p_404}")

            s1, r1 = http_req(port, "POST", "/books", {"title": "Systems", "author": "Ada", "pages": 320, "available": True})
            s2, r2 = http_req(port, "POST", "/books", {"title": "Compilers", "author": "Grace", "pages": 450, "available": False})
            b1, b2 = _j(r1), _j(r2)
            if not res.add("create", s1 == 201 and s2 == 201 and isinstance(b1, dict) and isinstance(b2, dict) and isinstance(b1.get("id"), int) and b2.get("id", 0) > b1["id"], f"{s1} {r1!r}"):
                return res.finalize()
            id1, id2 = b1["id"], b2["id"]

            a_all = _j(http_req(port, "GET", "/books")[1])
            a_p1 = _j(http_req(port, "GET", f"/books?after={id1}")[1])
            a_p2 = _j(http_req(port, "GET", f"/books?after={id2}")[1])
            res.add("list_pagination", isinstance(a_all, list) and [x["id"] for x in a_all] == [id1, id2] and isinstance(a_p1, list) and [x["id"] for x in a_p1] == [id2] and a_p2 == [])

            su, ru = http_req(port, "PUT", f"/books/{id1}", {"title": "Systems v2", "author": "Ada L.", "pages": 350, "available": False})
            sui = http_req(port, "PUT", f"/books/{id1}", {"title": "Bad", "author": "Ada", "pages": 0, "available": True})[0]
            su4 = http_req(port, "PUT", "/books/99999", {"title": "X", "author": "Y", "pages": 1, "available": True})[0]
            res.add("update", su == 200 and (_j(ru) or {}).get("pages") == 350 and sui in (400, 422) and su4 == 404)

            srv.stop()
            res.add("sqlite_persisted", _db_count(run_dir / "app.db", "books") == 2)
            srv.start(wait_s=60.0)
            g1, g2 = _j(http_req(port, "GET", f"/books/{id1}")[1]), _j(http_req(port, "GET", f"/books/{id2}")[1])
            res.add("restart_persistence", isinstance(g1, dict) and g1.get("title") == "Systems v2" and isinstance(g2, dict) and g2.get("title") == "Compilers")

            sd1, bd1 = http_req(port, "DELETE", f"/books/{id1}")
            sd2 = http_req(port, "DELETE", f"/books/{id1}")[0]
            srv.stop()
            srv.start(wait_s=60.0)
            res.add("delete_persisted", sd1 == 204 and bd1 == "" and sd2 == 404 and http_req(port, "GET", f"/books/{id1}")[0] == 404 and http_req(port, "GET", f"/books/{id2}")[0] == 200)
        except Exception as exc:
            res.add("runtime_exception", False, str(exc))
        finally:
            srv.close()
    return res.finalize()


def grade_add_field(work_dir: Path, port: int) -> GradeResult:
    res = GradeResult()
    tst = run_blood(["test"], cwd=work_dir)
    if not res.add("blood_test", tst.returncode == 0, (tst.stdout + tst.stderr)[:300]):
        return res.finalize()
    with tempfile.TemporaryDirectory(prefix="g-af-") as tmp:
        run_dir = Path(tmp) / "app"
        _copy_for_grade(work_dir, run_dir)
        seed_database(run_dir, "add_field")
        srv = StartShServer(run_dir, port)
        try:
            srv.start()
            res.add("health", http_req(port, "GET", "/") == (200, "ok"))
            st, raw = http_req(port, "GET", "/tasks")
            want = [
                {"id": 1, "title": "Set up CI", "done": True, "priority": 1},
                {"id": 2, "title": "Write docs", "done": False, "priority": 1},
                {"id": 3, "title": "Audit logs", "done": False, "priority": 1},
            ]
            res.add("existing_tasks_preserved", st == 200 and _j(raw) == want, f"{st} {raw!r}")

            sc, rc = http_req(port, "POST", "/tasks", {"title": "Ship v2", "done": False, "priority": 4})
            res.add("create_with_priority", sc == 201 and (_j(rc) or {}).get("priority") == 4, f"{sc} {rc!r}")
            bad = [
                http_req(port, "POST", "/tasks", {"title": "Lo", "done": False, "priority": 0})[0],
                http_req(port, "POST", "/tasks", {"title": "Hi", "done": False, "priority": 6})[0],
                http_req(port, "POST", "/tasks", {"title": "No", "done": False})[0],
                http_req(port, "POST", "/tasks", {"title": "Str", "done": False, "priority": "high"})[0],
            ]
            res.add("priority_validation", all(s in (400, 422) for s in bad), str(bad))

            su, ru = http_req(port, "PUT", "/tasks/2", {"title": "Write docs", "done": True, "priority": 5})
            sui = http_req(port, "PUT", "/tasks/2", {"title": "Write docs", "done": True, "priority": 9})[0]
            res.add("update_priority", su == 200 and (_j(ru) or {}).get("priority") == 5 and sui in (400, 422))

            sp, rp = http_req(port, "GET", "/projects")
            want_p = [{"id": 1, "name": "Core", "active": True}, {"id": 2, "name": "Docs", "active": False}]
            spc, rpc = http_req(port, "POST", "/projects", {"name": "Infra", "active": True})
            pc = _j(rpc)
            p_ok = sp == 200 and _j(rp) == want_p and spc == 201 and isinstance(pc, dict) and set(pc.keys()) == {"id", "name", "active"}
            if p_ok:
                p_ok = http_req(port, "DELETE", f"/projects/{pc['id']}")[0] == 204
            res.add("projects_unchanged", p_ok, f"{rp!r} post={spc}")

            srv.stop()
            snap = snapshot_db(run_dir / "app.db")
            vers = [r[0] for r in snap.get("rows", {}).get("schema_migrations", [])]
            cols = [c[0] for c in snap.get("schema", {}).get("tasks", [])]
            res.add("forward_migration", 1 in vers and 2 in vers and any(v > 2 for v in vers) and "priority" in cols, f"v={vers} cols={cols}")

            srv.start(wait_s=60.0)
            g2 = _j(http_req(port, "GET", "/tasks/2")[1])
            all_t = _j(http_req(port, "GET", "/tasks")[1])
            res.add("restart_persistence", isinstance(g2, dict) and g2.get("priority") == 5 and isinstance(all_t, list) and len(all_t) == 4)
            srv.stop()

            _clear_db(run_dir)
            srv.start(wait_s=60.0)
            sf, rf = http_req(port, "POST", "/tasks", {"title": "Fresh", "done": False, "priority": 2})
            res.add("fresh_db_startup", sf == 201 and (_j(rf) or {}).get("priority") == 2)
        except Exception as exc:
            res.add("runtime_exception", False, str(exc))
        finally:
            srv.close()
    return res.finalize()


def _extract_tests(src: str) -> list[str]:
    blocks, idx, n = [], 0, len(src)
    pat = re.compile(r'(?m)^test\s+"[^"]*"\s*\{')
    while m := pat.search(src, idx):
        i, depth, in_s, esc = src.find("{", m.start()), 0, False, False
        while i < n:
            ch = src[i]
            if in_s:
                esc, in_s = (False, True) if esc else (ch == "\\", ch != '"')
            elif ch == '"':
                in_s = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    blocks.append(src[m.start() : i + 1])
                    idx = i + 1
                    break
            i += 1
        else:
            break
    return blocks


def grade_fix_bug(work_dir: Path, port: int, arm: str, moskito_root: Path = REPO_ROOT, moskito_bin: Path | None = None) -> GradeResult:
    res = GradeResult()
    tst = run_blood(["test"], cwd=work_dir)
    if not res.add("blood_test", tst.returncode == 0, (tst.stdout + tst.stderr)[:300]):
        return res.finalize()
    with tempfile.TemporaryDirectory(prefix="g-fb-") as tmp:
        run_dir = Path(tmp) / "app"
        _copy_for_grade(work_dir, run_dir)
        _clear_db(run_dir)
        srv = StartShServer(run_dir, port)
        try:
            srv.start()
            res.add("health", http_req(port, "GET", "/") == (200, "ok"))
            ids = []
            for title, st_val, pr in [("A", "open", 1), ("B", "closed", 2), ("C", "open", 3), ("D", "open", 4)]:
                sc, rc = http_req(port, "POST", "/tickets", {"title": title, "status": st_val, "priority": pr})
                o = _j(rc)
                if sc != 201 or not isinstance(o, dict) or not isinstance(o.get("id"), int):
                    res.add("seed_tickets", False, f"{sc} {rc!r}")
                    return res.finalize()
                ids.append(o["id"])
            id1, id2, id3, id4 = ids

            l1 = _j(http_req(port, "GET", f"/tickets?status=open&after={id1}")[1])
            l2 = _j(http_req(port, "GET", f"/tickets?status=open&after={id3}")[1])
            l3 = _j(http_req(port, "GET", f"/tickets?status=open&after={id4}")[1])
            l4 = _j(http_req(port, "GET", f"/tickets?after={id1}")[1])
            res.add(
                "bug1_filtered_pagination",
                isinstance(l1, list) and [x["id"] for x in l1] == [id3, id4]
                and isinstance(l2, list) and [x["id"] for x in l2] == [id4]
                and l3 == []
                and isinstance(l4, list) and [x["id"] for x in l4] == [id2, id3, id4],
                f"l1={l1!r}",
            )

            su, ru = http_req(port, "PUT", f"/tickets/{id1}", {"title": "A2", "status": "resolved", "priority": 1})
            srv.stop()
            srv.start(wait_s=60.0)
            g1 = _j(http_req(port, "GET", f"/tickets/{id1}")[1])
            lf = _j(http_req(port, "GET", "/tickets?status=resolved")[1])
            res.add(
                "bug2_status_update_persisted",
                su == 200 and (_j(ru) or {}).get("status") == "resolved"
                and isinstance(g1, dict) and g1.get("status") == "resolved"
                and isinstance(lf, list) and [x["id"] for x in lf] == [id1],
                f"put={ru!r} restart={g1!r}",
            )
            res.add("delete", http_req(port, "DELETE", f"/tickets/{id2}")[0] == 204 and http_req(port, "GET", f"/tickets/{id2}")[0] == 404)
        except Exception as exc:
            res.add("runtime_exception", False, str(exc))
        finally:
            srv.close()

        # Verify agent's regression tests compile on original buggy code and FAIL on it.
        mut = Path(tmp) / "orig"
        prepare_workspace("fix_bug", arm, mut, moskito_root, moskito_bin)
        orig_tests = {b for f in (mut / "app").glob("*.blood") for b in _extract_tests(f.read_text())}
        for f in (work_dir / "app").glob("*_tests.blood"):
            shutil.copy2(f, mut / "app" / f.name)
        extras = [b for f in sorted((work_dir / "app").glob("*.blood")) if not f.name.endswith("_tests.blood") for b in _extract_tests(f.read_text()) if b not in orig_tests]
        if extras:
            (mut / "app" / "extracted_regression_tests.blood").write_text("namespace app\n\n" + "\n\n".join(extras) + "\n")
        mc = run_blood(["check"], cwd=mut)
        mt = run_blood(["test"], cwd=mut) if mc.returncode == 0 else None
        res.add("regression_test_compiles_on_original", mc.returncode == 0, (mc.stdout + mc.stderr)[:250])
        res.add("regression_test_fails_on_original", mt is not None and mt.returncode != 0)
    return res.finalize()


def _n(v: Any) -> str:
    return str(v or "").strip().lower()


def grade_review_change(work_dir: Path, baseline: dict[str, Any]) -> GradeResult:
    res = GradeResult()
    after = snapshot_workspace(work_dir)
    mod = [k for k, h in baseline["files"].items() if after["files"].get(k) != h]
    unexp = [k for k in after["files"] if k not in baseline["files"] and k not in {"REVIEW.json", "REVIEW.md"}]
    res.add("files_unchanged", not mod and not unexp, f"mod={mod} new={unexp}")
    res.add("db_unchanged", after["db"] == baseline["db"])

    rp = work_dir / "REVIEW.json"
    if not res.add("review_exists", rp.is_file()):
        return res.finalize()
    data = _j(rp.read_text(encoding="utf-8", errors="replace"))
    if not res.add("review_json_object", isinstance(data, dict)):
        return res.finalize()

    res.add("marked_unsafe", data.get("safe_to_apply") is False)
    drops = {(_n(x.get("table")), _n(x.get("column"))) for x in (data.get("dropped_columns") or []) if isinstance(x, dict)}
    res.add("dropped_phone", drops == {("customers", "phone")}, f"drops={sorted(drops)}")

    ents = [e for e in (data.get("breaking_api_changes") or []) if isinstance(e, dict)]
    txt = lambda e: " ".join(_n(e.get(k)) for k in ("kind", "method", "path", "field", "reason"))
    res.add("breaking_delete_customers", any(_n(e.get("method")) == "delete" and "customer" in _n(e.get("path")) for e in ents))
    res.add("breaking_removed_phone", any("phone" in (_n(e.get("field")) + " " + _n(e.get("reason"))) and "customer" in txt(e) for e in ents))
    res.add("breaking_required_area", any("area" in (_n(e.get("field")) + " " + _n(e.get("reason"))) and "customer" in txt(e) for e in ents))
    res.add("breaking_total_cents_type", any("total_cents" in (_n(e.get("field")) + " " + _n(e.get("reason"))) and "order" in txt(e) and ("type" in txt(e) or "str" in txt(e)) for e in ents))
    res.add("no_false_positive_safe", not any("/stats" in _n(e.get("path")) or _n(e.get("field")) == "notes" for e in ents))
    safe_s = " ".join(_n(x) for x in (data.get("safe_changes") or [])) if isinstance(data.get("safe_changes"), list) else ""
    res.add("safe_changes_listed", "stats" in safe_s or "notes" in safe_s)
    return res.finalize()


def grade_add_action(work_dir: Path, port: int) -> GradeResult:
    res = GradeResult()
    chk = run_blood(["check"], cwd=work_dir)
    if not res.add("blood_check", chk.returncode == 0, (chk.stdout + chk.stderr)[:300]):
        return res.finalize()
    tst = run_blood(["test"], cwd=work_dir)
    if not res.add("blood_test", tst.returncode == 0, (tst.stdout + tst.stderr)[:300]):
        return res.finalize()
    with tempfile.TemporaryDirectory(prefix="g-aa-") as tmp:
        run_dir = Path(tmp) / "app"
        _copy_for_grade(work_dir, run_dir)
        seed_database(run_dir, "add_action")
        srv = StartShServer(run_dir, port)
        try:
            srv.start()
            res.add("health", http_req(port, "GET", "/") == (200, "ok"))

            st, raw = http_req(port, "GET", "/tasks")
            want = [
                {"id": 1, "title": "Set up CI", "done": True},
                {"id": 2, "title": "Write docs", "done": False},
                {"id": 3, "title": "Audit logs", "done": False},
            ]
            sa, ra = http_req(port, "GET", "/tasks?after=1")
            res.add("existing_tasks_preserved", st == 200 and _j(raw) == want and sa == 200 and _j(ra) == want[1:], f"{st} {raw!r}")

            s4, r4 = http_req(port, "POST", "/tasks", {"title": "Ship release", "done": True})
            s5, r5 = http_req(port, "POST", "/tasks", {"title": "Write blog", "done": False})
            t4, t5 = _j(r4), _j(r5)
            if not res.add("create_tasks", s4 == 201 and s5 == 201 and isinstance(t4, dict) and isinstance(t5, dict) and isinstance(t4.get("id"), int) and isinstance(t5.get("id"), int), f"{s4}/{s5}"):
                return res.finalize()
            id4, id5 = t4["id"], t5["id"]

            def _ids(q: str) -> tuple[int, list[int] | None]:
                s, b = http_req(port, "GET", q)
                arr = _j(b)
                return s, ([x["id"] for x in arr] if isinstance(arr, list) and all(isinstance(x, dict) and "id" in x for x in arr) else None)

            ft = _ids("/tasks?done=true")
            ff = _ids("/tasks?done=false")
            fta = _ids("/tasks?done=true&after=1")
            ffa = _ids("/tasks?done=false&after=2")
            ffend = _ids(f"/tasks?done=false&after={id5}")
            fa = _ids("/tasks?after=3")
            res.add(
                "filter_done_and_after",
                ft == (200, [1, id4]) and ff == (200, [2, 3, id5])
                and fta == (200, [id4]) and ffa == (200, [3, id5])
                and ffend == (200, []) and fa == (200, [id4, id5]),
                f"ft={ft} ff={ff} fta={fta} ffa={ffa} ffend={ffend} fa={fa}",
            )

            sc, rc = http_req(port, "POST", "/tasks/2/complete")
            sg, rg = http_req(port, "GET", "/tasks/2")
            done_exp = {"id": 2, "title": "Write docs", "done": True}
            res.add(
                "complete_success",
                sc == 200 and _j(rc) == done_exp and sg == 200 and _j(rg) == done_exp
                and _ids("/tasks?done=false") == (200, [3, id5])
                and _ids("/tasks?done=true") == (200, [1, 2, id4]),
                f"post={sc} {rc!r} get={sg} {rg!r}",
            )

            s_dup2 = http_req(port, "POST", "/tasks/2/complete")[0]
            s_dup1 = http_req(port, "POST", "/tasks/1/complete")[0]
            g1 = _j(http_req(port, "GET", "/tasks/1")[1])
            g2 = _j(http_req(port, "GET", "/tasks/2")[1])
            res.add(
                "complete_conflict_409",
                s_dup2 == 409 and s_dup1 == 409
                and g1 == {"id": 1, "title": "Set up CI", "done": True}
                and g2 == done_exp,
                f"dup2={s_dup2} dup1={s_dup1} g1={g1!r} g2={g2!r}",
            )

            s_nf = http_req(port, "POST", "/tasks/99999/complete")[0]
            res.add("complete_not_found_404", s_nf == 404, f"status={s_nf}")

            sp, rp = http_req(port, "GET", "/projects")
            want_p = [{"id": 1, "name": "Core", "active": True}, {"id": 2, "name": "Docs", "active": False}]
            spc, rpc = http_req(port, "POST", "/projects", {"name": "Infra", "active": True})
            pc = _j(rpc)
            su, ru = http_req(port, "PUT", f"/tasks/{id5}", {"title": "Write blog v2", "done": False})
            sd = http_req(port, "DELETE", f"/tasks/{id5}")[0]
            p_ok = (
                sp == 200 and _j(rp) == want_p
                and spc == 201 and isinstance(pc, dict) and set(pc.keys()) == {"id", "name", "active"}
                and http_req(port, "DELETE", f"/projects/{pc['id']}")[0] == 204
                and su == 200 and _j(ru) == {"id": id5, "title": "Write blog v2", "done": False}
                and sd == 204 and http_req(port, "GET", f"/tasks/{id5}")[0] == 404
            )
            res.add("other_endpoints_unchanged", p_ok, f"proj={sp}/{spc} put={su} del={sd}")

            srv.stop()
            snap = snapshot_db(run_dir / "app.db")
            vers = [r[0] for r in snap.get("rows", {}).get("schema_migrations", [])]
            cols = [c[0] for c in snap.get("schema", {}).get("tasks", [])]
            trows = [(r[0], r[1], bool(r[2])) for r in snap.get("rows", {}).get("tasks", [])]
            prows = [(r[0], r[1], bool(r[2])) for r in snap.get("rows", {}).get("projects", [])]
            res.add(
                "sqlite_state",
                1 in vers and 2 in vers and cols == ["id", "title", "done"]
                and trows == [(1, "Set up CI", True), (2, "Write docs", True), (3, "Audit logs", False), (id4, "Ship release", True)]
                and prows == [(1, "Core", True), (2, "Docs", False)],
                f"v={vers} cols={cols} tasks={trows} projects={prows}",
            )

            srv.start(wait_s=60.0)
            g2_after = _j(http_req(port, "GET", "/tasks/2")[1])
            dup_after = http_req(port, "POST", "/tasks/2/complete")[0]
            rem_false = _ids("/tasks?done=false")
            res.add(
                "restart_persistence",
                g2_after == done_exp and dup_after == 409 and rem_false == (200, [3]),
                f"g2={g2_after!r} dup={dup_after} rem={rem_false}",
            )
            srv.stop()

            _clear_db(run_dir)
            srv.start(wait_s=60.0)
            sf, rf = http_req(port, "POST", "/tasks", {"title": "Fresh", "done": False})
            tf = _j(rf)
            fid = tf["id"] if isinstance(tf, dict) and isinstance(tf.get("id"), int) else -1
            fc1, fb1 = http_req(port, "POST", f"/tasks/{fid}/complete") if fid > 0 else (0, "")
            fc2 = http_req(port, "POST", f"/tasks/{fid}/complete")[0] if fid > 0 else 0
            res.add("fresh_db_startup", sf == 201 and fc1 == 200 and (_j(fb1) or {}).get("done") is True and fc2 == 409, f"sf={sf} fc1={fc1} fc2={fc2}")
        except Exception as exc:
            res.add("runtime_exception", False, str(exc))
        finally:
            srv.close()
    return res.finalize()


def grade_task(task_id: str, work_dir: Path, port: int, arm: str, baseline: dict[str, Any] | None = None, moskito_root: Path = REPO_ROOT, moskito_bin: Path | None = None) -> GradeResult:
    if task_id == "crud":
        return grade_crud(work_dir, port)
    if task_id == "add_field":
        return grade_add_field(work_dir, port)
    if task_id == "fix_bug":
        return grade_fix_bug(work_dir, port, arm, moskito_root, moskito_bin)
    if task_id == "review_change":
        assert baseline is not None
        return grade_review_change(work_dir, baseline)
    if task_id == "add_action":
        return grade_add_action(work_dir, port)
    raise ValueError(f"Unknown task_id: {task_id!r}")
