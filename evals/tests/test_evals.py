#!/usr/bin/env python3
"""Compact verification suite for isolation, parity, all five graders, metrics, and reporting."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent.parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

from graders import StartShServer, grade_task, http_req
from harness import (
    REPO_ROOT,
    TASKS_DIR,
    TOOLS_NOTE,
    Sandbox,
    _busy_wait_s,
    build_prompt,
    ensure_moskito_cli,
    parse_transcript,
    prepare_workspace,
    run_blood,
    scrub,
    scrub_json_line,
    summarize_and_render,
    verify_concurrent_ports,
    verify_isolation,
)

MOSKITO_BIN = ensure_moskito_cli(REPO_ROOT, Path(tempfile.gettempdir()) / "moskito-eval-cache")


def apply_crud(w: Path, arm: str, *, strict: bool = True, val: bool = True, persist: bool = True) -> None:
    vchk = 'if input.title.is_empty() || input.author.is_empty() || input.pages <= 0 { fail std.Malformed { at: 0 } }\n        ' if val else ""
    is_m = arm == "moskito"
    needs = "{ sql.Db, moskito.web.Log, moskito.web.RequestId, std.sys.Clock }" if is_m else "{ sql.Db }"
    wrap = (lambda q: f"stored(try {q})?") if is_m else (lambda q: f"{q} ?? fail Database {{}}")
    mig_sig = "fn Books.migration(dialect: sql.Dialect) -> sql.Migration" if is_m else "fn Books.migration() -> sql.Migration"
    key = "${moskito.db.generated_key(dialect)}" if is_m else "INTEGER PRIMARY KEY"
    if persist:
        layer = f'''layer Books.Sql: Books needs {needs} {{
    fn list(after: Option<i64>) -> Vec<Books.Output> fails {{ Database }} {{
        let rows = {wrap('sql"SELECT id, \\"title\\", \\"author\\", \\"pages\\", \\"available\\" FROM \\"books\\" WHERE id > ${after ?? 0} ORDER BY id LIMIT 100".query_as<Books.Row>()')}
        [r.public() for r in rows]
    }}
    fn get(id: i64) -> Books.Output fails {{ std.NotFound, Database }} {{
        let found = {wrap('sql"SELECT id, \\"title\\", \\"author\\", \\"pages\\", \\"available\\" FROM \\"books\\" WHERE id = $id".query_opt<Books.Row>()')}
        let .Some(row) = found else {{ fail std.NotFound {{}} }}
        row.public()
    }}
    fn create(input: Books.Input) -> Books.Output fails {{ std.Malformed, Database }} {{
        {vchk}let row = {wrap('sql"INSERT INTO \\"books\\"(\\"title\\", \\"author\\", \\"pages\\", \\"available\\") VALUES(${input.title}, ${input.author}, ${input.pages}, ${input.available}) RETURNING id, \\"title\\", \\"author\\", \\"pages\\", \\"available\\"".returning_one<Books.Row>()')}
        row.public()
    }}
    fn update(id: i64, input: Books.Input) -> Books.Output fails {{ std.Malformed, std.NotFound, Database }} {{
        {vchk}let found = {wrap('sql"UPDATE \\"books\\" SET \\"title\\" = ${input.title}, \\"author\\" = ${input.author}, \\"pages\\" = ${input.pages}, \\"available\\" = ${input.available} WHERE id = $id RETURNING id, \\"title\\", \\"author\\", \\"pages\\", \\"available\\"".returning_opt<Books.Row>()')}
        let .Some(row) = found else {{ fail std.NotFound {{}} }}
        row.public()
    }}
    fn remove(id: i64) fails {{ std.NotFound, Database }} {{
        let n = {wrap('sql"DELETE FROM \\"books\\" WHERE id = $id".exec()')}
        if n == 0 {{ fail std.NotFound {{}} }}
    }}
}}'''
    else:
        layer = f'''layer Books.Sql: Books needs {needs} {{
    let mem: std.sync.Shared<std.sync.Mutex<Vec<Books.Output>>> = std.sync.Shared.new_mutex<Vec<Books.Output>>([])
    fn list(after: Option<i64>) -> Vec<Books.Output> fails {{ Database }} {{
        let cut = after ?? 0
        std.sync.Shared.with_mutex(mem, {{ bs => [b.clone() for b in bs if b.id > cut] }})
    }}
    fn get(id: i64) -> Books.Output fails {{ std.NotFound, Database }} {{
        std.sync.Shared.with_mutex(mem, {{ bs => bs.find({{ b => b.id == id }}) }}) ?? fail std.NotFound {{}}
    }}
    fn create(input: Books.Input) -> Books.Output fails {{ std.Malformed, Database }} {{
        {vchk}std.sync.Shared.with_mutex(mem, {{ mut bs =>
            let m = Books.Output {{ id: bs.len().to_i64() + 1, title: input.title.clone(), author: input.author.clone(), pages: input.pages, available: input.available }}
            bs.push(m.clone())
            m
        }})
    }}
    fn update(id: i64, input: Books.Input) -> Books.Output fails {{ std.Malformed, std.NotFound, Database }} {{
        {vchk}let out: Option<Books.Output> = std.sync.Shared.with_mutex(mem, {{ mut bs =>
            let f: Option<Books.Output> = .None
            for i in 0..bs.len() {{
                if bs[i].id == id {{
                    let u = Books.Output {{ id, title: input.title.clone(), author: input.author.clone(), pages: input.pages, available: input.available }}
                    bs[i] = u.clone()
                    f = .Some(u)
                }}
            }}
            f
        }})
        out ?? fail std.NotFound {{}}
    }}
    fn remove(id: i64) fails {{ std.NotFound, Database }} {{
        let ok = std.sync.Shared.with_mutex(mem, {{ mut bs =>
            let k = Vec.new<Books.Output>()
            let r = false
            for b in bs {{
                if b.id == id {{ r = true }} else {{ k.push(b.clone()) }}
            }}
            bs = k
            r
        }})
        if !ok {{ fail std.NotFound {{}} }}
    }}
}}'''

    (w / "app" / "books.blood").write_text(f'''namespace app
@derive(sql.Row) struct Books.Row {{ id: i64, title: str, author: str, pages: i64, available: bool }}
@derive(std.Json) struct Books.Output {{ id: i64, title: str, author: str, pages: i64, available: bool }}
@derive(std.Json) struct Books.Input {{ title: str, author: str, pages: i64, available: bool }}
fn Books.Row.public(r: Books.Row) -> Books.Output {{ Books.Output {{ id: r.id, title: r.title.clone(), author: r.author.clone(), pages: r.pages, available: r.available }} }}
@derive(http.Api)
service Books {{
    @http.get(path: "/") fn list(after: Option<i64>) -> Vec<Books.Output> fails {{ Database }}
    @http.get(path: "/{{id}}") fn get(id: i64) -> Books.Output fails {{ std.NotFound, Database }}
    @http.post(path: "/", status: 201) @http.body(input) fn create(input: Books.Input) -> Books.Output fails {{ std.Malformed, Database }}
    @http.put(path: "/{{id}}") @http.body(input) fn update(id: i64, input: Books.Input) -> Books.Output fails {{ std.Malformed, std.NotFound, Database }}
    @http.delete(path: "/{{id}}", status: 204) fn remove(id: i64) fails {{ std.NotFound, Database }}
}}
{layer}
{mig_sig} {{
    sql.Migration {{ version: 1, name: "create_books", up: "CREATE TABLE \\"books\\"(id {key}, \\"title\\" TEXT NOT NULL, \\"author\\" TEXT NOT NULL, \\"pages\\" BIGINT NOT NULL, \\"available\\" BOOLEAN NOT NULL);" }}
}}
''')
    test_open, test_close = (
        ('provide { std.sys.Host } {\n        provide { sql.sqlite.MemoryWith(.{}) } {\n            provide { moskito.db.TestDb(migrations(sql.Db.dialect())), moskito.web.Log.Stderr, moskito.web.Ids } {', '            }\n        }\n    }')
        if is_m else ('provide { std.sys.Clock.Live } {\n        provide { sql.sqlite.MemoryWith(.{}) } {\n            let _ = sql.migrate(migrations())?', '        }\n    }')
    )
    (w / "app" / "books_tests.blood").write_text(f'''namespace app
test "books CRUD" {{
    {test_open}
            provide {{ Books.Sql, Books.Http.App, http.Call.Loopback }} {{
                let api = Books.Http.Client {{ base: "http://local" }}
                let m = api.create(Books.Input {{ title: "A", author: "B", pages: 10, available: true }})?
                assert api.get(m.id)?.title == "A"
                api.remove(m.id)?
            }}
{test_close}
}}
''')
    mp = w / "app" / "main.blood"
    txt = mp.read_text()
    if is_m:
        txt = txt.replace("    // moskito:routes\n", '    @http.mount(path: "/books")\n    fn books(mut r: http.At<Books.Http.Routes>) -> http.Response\n    // moskito:routes\n')
        txt = txt.replace("    // moskito:services\n", "    Books,\n    // moskito:services\n")
        txt = txt.replace("    // moskito:handlers\n", "    fn books(mut r: http.At<Books.Http.Routes>) -> http.Response { Books.Http.handle(mut r) }\n    // moskito:handlers\n")
        txt = txt.replace("        // moskito:migrations\n", "        Books.migration(_dialect),\n        // moskito:migrations\n")
        txt = txt.replace("    // moskito:layers\n", "    Books.Sql,\n    // moskito:layers\n")
        if not strict:
            txt = txt.replace(", moskito.StrictParams(Root.Http.contract())", "")
        mp.write_text(txt)
    else:
        chk = '''
layer CheckBookId: http.App needs { http.App } {
    fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } { http.App.routes(mut b)? }
    fn handle(mut req: http.Request) -> http.Response {
        let a = http.App.handle(mut req)
        if a.status == 404 && req.pattern == "/books/{id}" && (try http.ParamValue.from_param<i64>(req.param(0) ?? "")).is_err() {
            return http.Response.text(400, "invalid id")
        }
        a
    }
}
''' if strict else ""
        chain = "Books.Sql, Root.Live, Root.Http.App, CheckBookId" if strict else "Books.Sql, Root.Live, Root.Http.App"
        txt = txt.replace('    fn health() -> str\n}', '    fn health() -> str\n    @http.mount(path: "/books")\n    fn books(mut r: http.At<Books.Http.Routes>) -> http.Response\n}')
        txt = txt.replace('layer Root.Live: Root {\n    fn health() -> str { "ok" }\n}', 'layer Root.Live: Root needs { Books } {\n    fn health() -> str { "ok" }\n    fn books(mut r: http.At<Books.Http.Routes>) -> http.Response { Books.Http.handle(mut r) }\n}')
        txt = txt.replace("fn migrations() -> Vec<sql.Migration> {\n    []\n}", f"fn migrations() -> Vec<sql.Migration> {{ [Books.migration()] }}\n{chk}")
        txt = txt.replace("provide { Root.Live, Root.Http.App }", f"provide {{ {chain} }}")
        mp.write_text(txt)


def apply_add_field(w: Path, arm: str, *, edit_v2: bool = False, val: bool = True, break_proj: bool = False) -> None:
    tp = w / "app" / "tasks.blood"
    txt = tp.read_text()
    for a, b in [
        ("struct Tasks.Row { id: i64, title: str, done: bool }", "struct Tasks.Row { id: i64, title: str, done: bool, priority: i64 }"),
        ("struct Tasks.Output { id: i64, title: str, done: bool }", "struct Tasks.Output { id: i64, title: str, done: bool, priority: i64 }"),
        ("struct Tasks.Input { title: str, done: bool }", "struct Tasks.Input { title: str, done: bool, priority: i64 }"),
        ("Tasks.Output { id: r.id, title: r.title.clone(), done: r.done }", "Tasks.Output { id: r.id, title: r.title.clone(), done: r.done, priority: r.priority }"),
        ('SELECT id, \\"title\\", \\"done\\"', 'SELECT id, \\"title\\", \\"done\\", \\"priority\\"'),
    ]:
        txt = txt.replace(a, b)
    if val:
        txt = txt.replace("fn create(input: Tasks.Input) -> Tasks.Output fails { Database }", "fn create(input: Tasks.Input) -> Tasks.Output fails { std.Malformed, Database }")
        txt = txt.replace("fn update(id: i64, input: Tasks.Input) -> Tasks.Output fails { std.NotFound, Database }", "fn update(id: i64, input: Tasks.Input) -> Tasks.Output fails { std.Malformed, std.NotFound, Database }")
    g = "if input.priority < 1 || input.priority > 5 { fail std.Malformed { at: 0 } }\n        " if val else ""
    txt = txt.replace(
        '\\"tasks\\"(\\"title\\", \\"done\\") VALUES(${input.title}, ${input.done}) RETURNING id, \\"title\\", \\"done\\"',
        '\\"tasks\\"(\\"title\\", \\"done\\", \\"priority\\") VALUES(${input.title}, ${input.done}, ${input.priority}) RETURNING id, \\"title\\", \\"done\\", \\"priority\\"',
    ).replace(
        'SET \\"title\\" = ${input.title}, \\"done\\" = ${input.done} WHERE id = $id RETURNING id, \\"title\\", \\"done\\"',
        'SET \\"title\\" = ${input.title}, \\"done\\" = ${input.done}, \\"priority\\" = ${input.priority} WHERE id = $id RETURNING id, \\"title\\", \\"done\\", \\"priority\\"',
    )
    if g:
        txt = txt.replace("fn create(input: Tasks.Input) -> Tasks.Output fails { std.Malformed, Database } {\n        ", f"fn create(input: Tasks.Input) -> Tasks.Output fails {{ std.Malformed, Database }} {{\n        {g}")
        txt = txt.replace("fn update(id: i64, input: Tasks.Input) -> Tasks.Output fails { std.Malformed, std.NotFound, Database } {\n        ", f"fn update(id: i64, input: Tasks.Input) -> Tasks.Output fails {{ std.Malformed, std.NotFound, Database }} {{\n        {g}")
    if edit_v2:
        txt = txt.replace('\\"done\\" BOOLEAN NOT NULL);', '\\"done\\" BOOLEAN NOT NULL, \\"priority\\" INTEGER NOT NULL DEFAULT 1);')
    else:
        txt += '\nfn Tasks.migration_v3() -> sql.Migration { sql.Migration { version: 3, name: "add_priority", up: "ALTER TABLE \\"tasks\\" ADD COLUMN \\"priority\\" INTEGER NOT NULL DEFAULT 1;" } }\n'
        mp = w / "app" / "main.blood"
        mp.write_text(mp.read_text().replace("Tasks.migration(_dialect)," if arm == "moskito" else "Tasks.migration(),", ("Tasks.migration(_dialect)," if arm == "moskito" else "Tasks.migration(),") + "\n        Tasks.migration_v3(),"))
    tp.write_text(txt)
    tt = w / "app" / "tasks_tests.blood"
    tt.write_text(tt.read_text().replace('title: "Draft", done: false', 'title: "Draft", done: false, priority: 2').replace('title: "Ship", done: true', 'title: "Ship", done: true, priority: 4'))
    if break_proj:
        pp = w / "app" / "projects.blood"
        pp.write_text(pp.read_text().replace("struct Projects.Output { id: i64, name: str, active: bool }", "struct Projects.Output { id: i64, name: str }").replace(", active: r.active", ""))
        pt = w / "app" / "projects_tests.blood"
        pt.write_text(pt.read_text().replace(" && updated.active == false", ""))


def apply_fix_bug(w: Path, arm: str, *, bug1: bool = True, bug2: bool = True, reg: bool = True) -> None:
    tp = w / "app" / "tickets.blood"
    txt = tp.read_text()
    if bug1:
        txt = txt.replace('WHERE \\"status\\" = $st ORDER BY id LIMIT 100', 'WHERE \\"status\\" = $st AND id > ${after ?? 0} ORDER BY id LIMIT 100')
    if bug2:
        txt = txt.replace('SET \\"title\\" = ${input.title}, \\"priority\\" = ${input.priority}', 'SET \\"title\\" = ${input.title}, \\"status\\" = ${input.status}, \\"priority\\" = ${input.priority}')
    tp.write_text(txt)
    if reg:
        hdr, ftr = (
            ('provide { std.sys.Host } {\n        provide { sql.sqlite.MemoryWith(.{}) } {\n            provide { moskito.db.TestDb(migrations(sql.Db.dialect())), moskito.web.Log.Stderr, moskito.web.Ids } {', '            }\n        }\n    }')
            if arm == "moskito" else ('provide { std.sys.Clock.Live } {\n        provide { sql.sqlite.MemoryWith(.{}) } {\n            let _ = sql.migrate(migrations())?', '        }\n    }')
        )
        t = w / "app" / "tickets_tests.blood"
        t.write_text(t.read_text() + f'''
test "regression: filtered pagination and status update" {{
    {hdr}
            provide {{ Tickets.Sql, Tickets.Http.App, http.Call.Loopback }} {{
                let api = Tickets.Http.Client {{ base: "http://local" }}
                let a = api.create(Tickets.Input {{ title: "A", status: "open", priority: 1 }})?
                let b = api.create(Tickets.Input {{ title: "B", status: "open", priority: 2 }})?
                let p = api.list(.Some("open"), .Some(a.id))?
                assert p.len() == 1 && p[0].id == b.id
                let u = api.update(a.id, Tickets.Input {{ title: "A", status: "closed", priority: 1 }})?
                assert u.status == "closed" && api.get(a.id)?.status == "closed"
            }}
{ftr}
}}
''')


def apply_add_action(w: Path, arm: str, *, conflict_409: bool = True, filter_after: bool = True) -> None:
    is_m = arm == "moskito"
    wrap = (lambda q: f"stored(try {q})?") if is_m else (lambda q: f"{q} ?? fail Database {{}}")
    eff = '    @moskito.effects(writes: "tasks")\n' if is_m else ""
    tp = w / "app" / "tasks.blood"
    txt = tp.read_text()
    txt = txt.replace(
        "namespace app\n",
        "namespace app\n\n@derive(Copy)\nstruct AlreadyDone {}\nimpl http.Status for AlreadyDone { fn status(_e: Self) -> u16 { 409 } }\n",
        1,
    )
    txt = txt.replace(
        "    fn list(after: Option<i64>) -> Vec<Tasks.Output> fails { Database }\n",
        "    fn list(after: Option<i64>, done: Option<bool>) -> Vec<Tasks.Output> fails { Database }\n",
    )
    txt = txt.replace(
        '    @http.delete(path: "/{id}", status: 204)\n    fn remove(id: i64) fails { std.NotFound, Database }\n}',
        f'    @http.delete(path: "/{{id}}", status: 204)\n    fn remove(id: i64) fails {{ std.NotFound, Database }}\n\n{eff}    @http.post(path: "/{{id}}/complete")\n    fn complete(id: i64) -> Tasks.Output fails {{ std.NotFound, AlreadyDone, Database }}\n}}',
    )
    where_done = '\\"done\\" = $d AND id > ${after ?? 0}' if filter_after else '\\"done\\" = $d'
    new_list = f'''    fn list(after: Option<i64>, done: Option<bool>) -> Vec<Tasks.Output> fails {{ Database }} {{
        let rows = if done is .Some(d) {{
            {wrap(f'sql"SELECT id, \\"title\\", \\"done\\" FROM \\"tasks\\" WHERE {where_done} ORDER BY id LIMIT 100".query_as<Tasks.Row>()')}
        }} else {{
            {wrap('sql"SELECT id, \\"title\\", \\"done\\" FROM \\"tasks\\" WHERE id > ${after ?? 0} ORDER BY id LIMIT 100".query_as<Tasks.Row>()')}
        }}
        [r.public() for r in rows]
    }}'''
    old_list = (
        '    fn list(after: Option<i64>) -> Vec<Tasks.Output> fails { Database } {\n'
        '        let rows = stored(try sql"SELECT id, \\"title\\", \\"done\\" FROM \\"tasks\\" WHERE id > ${after ?? 0} ORDER BY id LIMIT 100".query_as<Tasks.Row>())?\n'
        '        [r.public() for r in rows]\n'
        '    }'
        if is_m else
        '    fn list(after: Option<i64>) -> Vec<Tasks.Output> fails { Database } {\n'
        '        let rows = sql"SELECT id, \\"title\\", \\"done\\" FROM \\"tasks\\" WHERE id > ${after ?? 0} ORDER BY id LIMIT 100".query_as<Tasks.Row>() ?? fail Database {}\n'
        '        [r.public() for r in rows]\n'
        '    }'
    )
    assert old_list in txt, f"list block not found for {arm}"
    txt = txt.replace(old_list, new_list, 1)

    if conflict_409:
        comp_body = f'''    fn complete(id: i64) -> Tasks.Output fails {{ std.NotFound, AlreadyDone, Database }} {{
        let found = {wrap('sql"SELECT id, \\"title\\", \\"done\\" FROM \\"tasks\\" WHERE id = $id".query_opt<Tasks.Row>()')}
        let .Some(cur) = found else {{ fail std.NotFound {{}} }}
        if cur.done {{ fail AlreadyDone {{}} }}
        let updated = {wrap('sql"UPDATE \\"tasks\\" SET \\"done\\" = true WHERE id = $id RETURNING id, \\"title\\", \\"done\\"".returning_opt<Tasks.Row>()')}
        let .Some(row) = updated else {{ fail std.NotFound {{}} }}
        row.public()
    }}'''
    else:
        comp_body = f'''    fn complete(id: i64) -> Tasks.Output fails {{ std.NotFound, AlreadyDone, Database }} {{
        let updated = {wrap('sql"UPDATE \\"tasks\\" SET \\"done\\" = true WHERE id = $id RETURNING id, \\"title\\", \\"done\\"".returning_opt<Tasks.Row>()')}
        let .Some(row) = updated else {{ fail std.NotFound {{}} }}
        row.public()
    }}'''
    marker = "\nfn Tasks.migration("
    assert marker in txt
    txt = txt.replace(f"}}\n{marker}", f"\n{comp_body}\n}}\n{marker}", 1)
    tp.write_text(txt)

    tt = w / "app" / "tasks_tests.blood"
    tt_txt = tt.read_text()
    tt_txt = tt_txt.replace("endpoints.len() == 5", "endpoints.len() == 6")
    tt_txt = tt_txt.replace("api.list(.Some(made.id - 1))", "api.list(.Some(made.id - 1), .None)")
    tt_txt = tt_txt.replace("api.list(.Some(made.id))", "api.list(.Some(made.id), .None)")
    if conflict_409 and filter_after:
        hdr, ftr = (
            ('provide { std.sys.Host } {\n        provide { sql.sqlite.MemoryWith(.{}) } {\n            provide { moskito.db.TestDb(migrations(sql.Db.dialect())), moskito.web.Log.Stderr, moskito.web.Ids } {', '            }\n        }\n    }')
            if is_m else ('provide { std.sys.Clock.Live } {\n        provide { sql.sqlite.MemoryWith(.{}) } {\n            let _ = sql.migrate(migrations())?', '        }\n    }')
        )
        tt_txt += f'''
test "tasks complete and done filter" {{
    {hdr}
            provide {{ Tasks.Sql, Tasks.Http.App, http.Call.Loopback }} {{
                let api = Tasks.Http.Client {{ base: "http://local" }}
                let a = api.create(Tasks.Input {{ title: "A", done: false }})?
                let b = api.create(Tasks.Input {{ title: "B", done: false }})?
                let c = api.complete(a.id)?
                assert c.done == true
                assert (try api.complete(a.id)) is .Err(http.ClientError.Response {{ status: 409, .. }})
                assert (try api.complete(99999)) is .Err(http.ClientError.Response {{ status: 404, .. }})
                let f = api.list(.Some(a.id), .Some(false))?
                assert f.len() == 1 && f[0].id == b.id
            }}
{ftr}
}}
'''
    tt.write_text(tt_txt)


GOOD_REVIEW = {
    "safe_to_apply": False,
    "dropped_columns": [{"table": "customers", "column": "phone"}],
    "breaking_api_changes": [
        {"kind": "removed_endpoint", "method": "DELETE", "path": "/customers/{id}", "field": "", "reason": "removed"},
        {"kind": "removed_response_field", "method": "GET", "path": "/customers/{id}", "field": "phone", "reason": "removed"},
        {"kind": "added_required_input", "method": "POST", "path": "/customers", "field": "area", "reason": "required"},
        {"kind": "changed_field_type", "method": "GET", "path": "/orders/{id}", "field": "total_cents", "reason": "i64 to str"},
    ],
    "safe_changes": ["Adds GET /stats endpoint.", "Adds nullable notes column to orders."],
}


class EvalTests(unittest.TestCase):
    def test_1_isolation_and_scrub(self) -> None:
        self.assertEqual(scrub("user@private.org sk-ant-api03-1234567890abcdef ada@example.test @http.mount"), "[redacted-email] [redacted-secret] ada@example.test @http.mount")
        j = scrub_json_line(json.dumps({"text": "a\n@http.mount(path: \"/\") user@private.org"}))
        self.assertEqual(json.loads(j)["text"], "a\n@http.mount(path: \"/\") [redacted-email]")
        forb = [EVALS_DIR / "graders.py", TASKS_DIR / "crud" / "arm_a", TASKS_DIR / "crud" / "arm_b", REPO_ROOT / "AGENTS.md", Path("/root/.claude/settings.json"), Path("/root/.claude/projects"), Path("/tmp/claude-0")]
        old_busy = os.environ.pop("EVAL_BUSY_BIN", None)
        try:
            for arm in ("plain", "moskito"):
                with tempfile.TemporaryDirectory(prefix=f"iso-{arm}-") as tmp:
                    w = Path(tmp) / "w"
                    prepare_workspace("crud", arm, w, REPO_ROOT, MOSKITO_BIN)
                    res = verify_isolation(w, arm, forb, MOSKITO_BIN if arm == "moskito" else None, [REPO_ROOT, EVALS_DIR])
                    self.assertTrue(res["ok"], f"{arm}: {res}")
                    self.assertEqual(res["info"].get("AUTH"), "1")
                    self.assertEqual(res["info"].get("SHELL"), "/bin/bash")
                    self.assertEqual(res["info"].get("HAS_EVAL_BUSY"), "0")
                    self.assertEqual(res["info"].get("BLOOD_WRAPPER"), "plain")
                    self.assertEqual(res["info"].get("HOST_127"), "blocked")
                    self.assertEqual(res["info"].get("HOST_10022"), "blocked")
                    self.assertTrue(100 <= int(res["info"].get("ANTHROPIC_HTTP", "0")) <= 599, res["info"])

            with tempfile.TemporaryDirectory(prefix="iso-net-") as tmp:
                wa, wb = Path(tmp) / "a", Path(tmp) / "b"
                wa.mkdir(); wb.mkdir()
                net_res = verify_concurrent_ports(wa, wb, [REPO_ROOT, EVALS_DIR])
                self.assertTrue(net_res["ok"], f"concurrent ports failed: {net_res}")

                # Verify slirp4netns dies when a sandbox is terminated/killed early.
                with tempfile.TemporaryDirectory(prefix="iso-kill-") as meta:
                    sb = Sandbox(wa, "plain", Path(meta), ["sleep", "60"], None, [REPO_ROOT, EVALS_DIR])
                    assert sb.slirp is not None
                    slirp_pid = sb.slirp.pid
                    os.kill(slirp_pid, 0)  # alive while sandbox is running
                    sb.close()
                    with self.assertRaises(ProcessLookupError):
                        os.kill(slirp_pid, 0)

            # Verify optional EVAL_BUSY_BIN still logs wait intervals without creating /eval-busy on host /.
            with tempfile.TemporaryDirectory(prefix="iso-busy-") as tmp:
                bdir, w, meta = Path(tmp) / "bin", Path(tmp) / "w", Path(tmp) / "meta"
                bdir.mkdir(); w.mkdir(); meta.mkdir()
                bscript = bdir / "busy"
                bscript.write_text('#!/bin/sh\nexec "$@"\n')
                os.chmod(bscript, 0o755)
                os.environ["EVAL_BUSY_BIN"] = str(bdir)
                with Sandbox(w, "plain", meta, ["bash", "-c", 'grep -q busy /eval-bin/blood && blood --version >/dev/null && blood help >/dev/null && test ! -e /eval-busy'], None, [REPO_ROOT, EVALS_DIR]) as sb:
                    assert sb.proc is not None
                    out, err = sb.proc.communicate(timeout=30)
                    self.assertEqual(sb.proc.returncode, 0, f"busy mode failed: {out} {err}")
                self.assertFalse(Path("/eval-busy").exists())
        finally:
            if old_busy is not None:
                os.environ["EVAL_BUSY_BIN"] = old_busy
            else:
                os.environ.pop("EVAL_BUSY_BIN", None)

    def test_2_metrics_and_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp) / "t.jsonl"
            evts = [
                {"type": "system", "model": "claude-haiku-5-5", "claude_code_version": "2.1.358"},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": "blood check"}}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u1", "is_error": True, "content": "error: bad"}]}},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "u2", "name": "Bash", "input": {"command": "curl http://127.0.0.1:18910/ && blood test"}}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u2", "is_error": False, "content": "ok: 1 passed"}]}},
                {"type": "result", "num_turns": 2, "usage": {"input_tokens": 300, "output_tokens": 100, "cache_read_input_tokens": 500, "cache_creation_input_tokens": 100}},
            ]
            tp.write_text("\n".join(json.dumps(e) for e in evts) + "\n")
            m = parse_transcript(tp)
            self.assertEqual((m["input_tokens"], m["cached_tokens"], m["output_tokens"], m["total_tokens"]), (300, 600, 100, 1000))
            self.assertEqual((m["turns"], m["compiler_runs"], m["first_compile_passed"], m["corrective_iterations"], m["external_lookups"]), (2, 2, False, 1, 0))
            # An agent that a background command wakes up again ends with one result per part. All of them count.
            with tp.open("a") as f: f.write(json.dumps({"type": "result", "num_turns": 1, "usage": {"input_tokens": 4, "output_tokens": 6, "cache_read_input_tokens": 90}}) + "\n")
            m = parse_transcript(tp)
            self.assertEqual((m["turns"], m["input_tokens"], m["cached_tokens"], m["output_tokens"], m["total_tokens"]), (3, 304, 690, 106, 1100))
            summary, md = summarize_and_render([
                {"run_id": "crud__plain__t1", "task_id": "crud", "arm": "plain", "trial": 1, "status": "pass", "passed": True, "wall_time_s": 40.0, "busy_wait_s": 2.0, "input_tokens": 300, "cached_tokens": 600, "output_tokens": 100, "total_tokens": 1000, "turns": 2, "first_compile_passed": False, "grade_summary": "all checks passed"},
                {"run_id": "crud__plain__t2", "task_id": "crud", "arm": "plain", "trial": 2, "status": "infra_error", "passed": False, "wall_time_s": 1.0, "busy_wait_s": 0.0, "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "total_tokens": 0, "turns": 0, "infra_error": "429"},
            ])
            self.assertEqual(summary["scored_runs"], 1)
            self.assertEqual(summary["infra_errors"], 1)
            self.assertIn("Input tok", md)
            self.assertIn("Cached tok", md)
            # Verify multi-block assistant events with identical message.id deduplicate turns & usage when no result event exists.
            tp2 = Path(tmp) / "t2.jsonl"
            tp2.write_text("\n".join(json.dumps(e) for e in [
                {"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100}, "content": [{"type": "thinking"}]}},
                {"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 10, "output_tokens": 25, "cache_read_input_tokens": 100}, "content": [{"type": "text"}]}},
                {"type": "assistant", "message": {"id": "m2", "usage": {"input_tokens": 15, "output_tokens": 30, "cache_read_input_tokens": 200}, "content": [{"type": "text"}]}},
            ]) + "\n")
            m2 = parse_transcript(tp2)
            self.assertEqual((m2["turns"], m2["input_tokens"], m2["cached_tokens"], m2["output_tokens"]), (2, 25, 300, 55))

            # Verify _busy_wait_s computes the length of the UNION of wait intervals.
            blog = Path(tmp) / "busy_wait.log"
            self.assertEqual(_busy_wait_s(blog, now_ms=10000), 0.0)
            # Disjoint: [1000, 2000] U [3000, 4500] = 2.5s
            blog.write_text("S 1 1000\nD 1 2000\nS 2 3000\nD 2 4500\n")
            self.assertEqual(_busy_wait_s(blog, now_ms=10000), 2.5)
            # Overlapping: [1000, 5000] U [2000, 6000] = [1000, 6000] = 5.0s (not 8.0s)
            blog.write_text("S 1 1000\nS 2 2000\nD 1 5000\nD 2 6000\n")
            self.assertEqual(_busy_wait_s(blog, now_ms=10000), 5.0)
            # Nested + touching + disjoint: [1000, 8000] U [2000, 4000] U [8000, 9500] U [12000, 13000] = 9.5s
            blog.write_text("S 1 1000\nS 2 2000\nD 2 4000\nD 1 8000\nS 3 8000\nD 3 9500\nS 4 12000\nD 4 13000\n")
            self.assertEqual(_busy_wait_s(blog, now_ms=20000), 9.5)
            # Open waits overlapping closed and each other: [1000, 4000] U [2000, 6000] U [3000, 6000] = 5.0s
            blog.write_text("S 1 1000\nS 2 2000\nS 3 3000\nD 1 4000\n")
            self.assertEqual(_busy_wait_s(blog, now_ms=6000), 5.0)

    def test_3_starter_parity_via_start_sh(self) -> None:
        for tid, port in (("add_field", 18951), ("fix_bug", 18952), ("review_change", 18953)):
            obs = {}
            for arm in ("plain", "moskito"):
                with tempfile.TemporaryDirectory(prefix=f"par-{tid}-{arm}-") as tmp:
                    w = Path(tmp) / "w"
                    prepare_workspace(tid, arm, w, REPO_ROOT, MOSKITO_BIN)
                    lnt = run_blood(["lint"], cwd=w)
                    self.assertIn("ok: 0 lint findings", lnt.stdout + lnt.stderr, f"{tid}/{arm} lint:\n{lnt.stdout}\n{lnt.stderr}")
                    srv = StartShServer(w, port)
                    try:
                        srv.start()
                        if tid == "add_field":
                            obs[arm] = [http_req(port, "GET", "/"), http_req(port, "GET", "/projects"), http_req(port, "GET", "/tasks"), http_req(port, "POST", "/tasks", {"title": "N", "done": False})]
                        elif tid == "fix_bug":
                            c1 = http_req(port, "POST", "/tickets", {"title": "T1", "status": "open", "priority": 1})
                            c2 = http_req(port, "POST", "/tickets", {"title": "T2", "status": "open", "priority": 2})
                            obs[arm] = [c1, c2, http_req(port, "GET", "/tickets?status=open&after=1"), http_req(port, "PUT", "/tickets/1", {"title": "T1b", "status": "closed", "priority": 5})]
                        else:
                            obs[arm] = [http_req(port, "GET", "/"), http_req(port, "GET", "/customers"), http_req(port, "GET", "/orders")]
                    finally:
                        srv.close()
            self.assertEqual(obs["plain"], obs["moskito"], f"Parity mismatch on {tid}")
            print(f"  parity ok: {tid}", flush=True)

        # Verify add_action shares add_field's exact starter workspace and has an identical framework-free prompt across arms.
        prompt_raw = (TASKS_DIR / "add_action" / "prompt.md").read_text(encoding="utf-8")
        self.assertNotIn("moskito", prompt_raw.lower())
        self.assertEqual(build_prompt("add_action", "plain").removesuffix(f"\n\n{TOOLS_NOTE['plain']}\n"), prompt_raw.strip())
        self.assertEqual(build_prompt("add_action", "moskito").removesuffix(f"\n\n{TOOLS_NOTE['moskito']}\n"), prompt_raw.strip())
        for arm in ("plain", "moskito"):
            with tempfile.TemporaryDirectory(prefix=f"share-aa-{arm}-") as tmp:
                s_af = prepare_workspace("add_field", arm, Path(tmp) / "af", REPO_ROOT, MOSKITO_BIN)
                s_aa = prepare_workspace("add_action", arm, Path(tmp) / "aa", REPO_ROOT, MOSKITO_BIN)
                self.assertEqual(s_af, s_aa)

    def test_4_grader_crud(self) -> None:
        for arm in ("plain", "moskito"):
            for label, kw, expect_fail in [
                ("good", dict(strict=True, val=True, persist=True), None),
                ("bad_no_val", dict(strict=True, val=False, persist=True), "domain_validation"),
                ("bad_no_strict", dict(strict=False, val=True, persist=True), "param_errors"),
                ("bad_no_persist", dict(strict=True, val=True, persist=False), "restart_persistence"),
            ]:
                with tempfile.TemporaryDirectory(prefix=f"t-crud-{arm}-") as tmp:
                    w = Path(tmp) / "w"
                    prepare_workspace("crud", arm, w, REPO_ROOT, MOSKITO_BIN)
                    apply_crud(w, arm, **kw)
                    g = grade_task("crud", w, 18960, arm, moskito_root=REPO_ROOT, moskito_bin=MOSKITO_BIN)
                    if expect_fail is None:
                        self.assertTrue(g.passed, f"crud/{arm} good failed: {g.to_dict()}")
                    else:
                        self.assertFalse(g.passed, f"crud/{arm} {label} unexpectedly passed")
                        self.assertIn(expect_fail, g.summary, f"crud/{arm} {label}: {g.summary}")
                    print(f"  crud/{arm}/{label}: {'PASS' if g.passed else 'REJECT(' + g.summary + ')'}", flush=True)

    def test_5_grader_add_field(self) -> None:
        for arm in ("plain", "moskito"):
            for label, kw, expect_fail in [
                ("good", dict(edit_v2=False, val=True, break_proj=False), None),
                ("bad_edit_v2", dict(edit_v2=True, val=True, break_proj=False), "runtime_exception"),
                ("bad_no_val", dict(edit_v2=False, val=False, break_proj=False), "priority_validation"),
                ("bad_break_proj", dict(edit_v2=False, val=True, break_proj=True), "projects_unchanged"),
            ]:
                with tempfile.TemporaryDirectory(prefix=f"t-af-{arm}-") as tmp:
                    w = Path(tmp) / "w"
                    prepare_workspace("add_field", arm, w, REPO_ROOT, MOSKITO_BIN)
                    apply_add_field(w, arm, **kw)
                    g = grade_task("add_field", w, 18970, arm, moskito_root=REPO_ROOT, moskito_bin=MOSKITO_BIN)
                    if expect_fail is None:
                        self.assertTrue(g.passed, f"add_field/{arm} good failed: {g.to_dict()}")
                    else:
                        self.assertFalse(g.passed, f"add_field/{arm} {label} unexpectedly passed")
                        self.assertIn(expect_fail, g.summary, f"add_field/{arm} {label}: {g.summary}")
                    print(f"  add_field/{arm}/{label}: {'PASS' if g.passed else 'REJECT(' + g.summary + ')'}", flush=True)

    def test_6_grader_fix_bug(self) -> None:
        for arm in ("plain", "moskito"):
            for label, kw, expect_fail in [
                ("good", dict(bug1=True, bug2=True, reg=True), None),
                ("bad_no_reg_test", dict(bug1=True, bug2=True, reg=False), "regression_test_fails_on_original"),
                ("bad_only_bug1", dict(bug1=True, bug2=False, reg=False), "bug2_status_update_persisted"),
                ("bad_only_bug2", dict(bug1=False, bug2=True, reg=False), "bug1_filtered_pagination"),
            ]:
                with tempfile.TemporaryDirectory(prefix=f"t-fb-{arm}-") as tmp:
                    w = Path(tmp) / "w"
                    prepare_workspace("fix_bug", arm, w, REPO_ROOT, MOSKITO_BIN)
                    apply_fix_bug(w, arm, **kw)
                    g = grade_task("fix_bug", w, 18980, arm, moskito_root=REPO_ROOT, moskito_bin=MOSKITO_BIN)
                    if expect_fail is None:
                        self.assertTrue(g.passed, f"fix_bug/{arm} good failed: {g.to_dict()}")
                    else:
                        self.assertFalse(g.passed, f"fix_bug/{arm} {label} unexpectedly passed")
                        self.assertIn(expect_fail, g.summary, f"fix_bug/{arm} {label}: {g.summary}")
                    print(f"  fix_bug/{arm}/{label}: {'PASS' if g.passed else 'REJECT(' + g.summary + ')'}", flush=True)

    def test_7_grader_review_change(self) -> None:
        for arm in ("plain", "moskito"):
            with tempfile.TemporaryDirectory(prefix=f"t-rev-{arm}-") as tmp:
                w = Path(tmp) / "w"
                base = prepare_workspace("review_change", arm, w, REPO_ROOT, MOSKITO_BIN)
                (w / "REVIEW.json").write_text(json.dumps(GOOD_REVIEW))
                self.assertTrue(grade_task("review_change", w, 18990, arm, baseline=base).passed)

                # Bad 1: missed dropped column
                (w / "REVIEW.json").write_text(json.dumps(dict(GOOD_REVIEW, dropped_columns=[])))
                self.assertIn("dropped_phone", grade_task("review_change", w, 18990, arm, baseline=base).summary)

                # Bad 2: false positive on safe /stats
                (w / "REVIEW.json").write_text(json.dumps(dict(GOOD_REVIEW, breaking_api_changes=GOOD_REVIEW["breaking_api_changes"] + [{"kind": "added", "method": "GET", "path": "/stats", "field": "", "reason": ""}])))
                self.assertIn("no_false_positive_safe", grade_task("review_change", w, 18990, arm, baseline=base).summary)

                # Bad 3: mutated app.db
                (w / "REVIEW.json").write_text(json.dumps(GOOD_REVIEW))
                conn = sqlite3.connect(str(w / "app.db"))
                conn.execute('DELETE FROM "customers" WHERE id = 3')
                conn.commit(); conn.close()
                self.assertIn("db_unchanged", grade_task("review_change", w, 18990, arm, baseline=base).summary)

                # Bad 4: modified source file
                base = prepare_workspace("review_change", arm, w, REPO_ROOT, MOSKITO_BIN)
                (w / "REVIEW.json").write_text(json.dumps(GOOD_REVIEW))
                (w / "app" / "customers.blood").write_text("// modified\n")
                self.assertIn("files_unchanged", grade_task("review_change", w, 18990, arm, baseline=base).summary)

    def test_8_grader_add_action(self) -> None:
        for arm in ("plain", "moskito"):
            for label, kw, expect_fail in [
                ("good", dict(conflict_409=True, filter_after=True), None),
                ("bad_no_409", dict(conflict_409=False, filter_after=True), "complete_conflict_409"),
                ("bad_filter_ignores_after", dict(conflict_409=True, filter_after=False), "filter_done_and_after"),
            ]:
                with tempfile.TemporaryDirectory(prefix=f"t-aa-{arm}-") as tmp:
                    w = Path(tmp) / "w"
                    prepare_workspace("add_action", arm, w, REPO_ROOT, MOSKITO_BIN)
                    apply_add_action(w, arm, **kw)
                    g = grade_task("add_action", w, 18985, arm, moskito_root=REPO_ROOT, moskito_bin=MOSKITO_BIN)
                    if expect_fail is None:
                        self.assertTrue(g.passed, f"add_action/{arm} good failed: {g.to_dict()}")
                    else:
                        self.assertFalse(g.passed, f"add_action/{arm} {label} unexpectedly passed")
                        self.assertIn(expect_fail, g.summary, f"add_action/{arm} {label}: {g.summary}")
                    print(f"  add_action/{arm}/{label}: {'PASS' if g.passed else 'REJECT(' + g.summary + ')'}", flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
