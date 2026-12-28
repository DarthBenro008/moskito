# Examples

Run these from the repository root. Where a smoke script exists, `examples/<name>/smoke.sh` builds the example, starts it and checks it with `curl`.

| Example | What it teaches | Run it |
| --- | --- | --- |
| [hello](hello/main.blood) | One typed route and what every public API needs around it | `blood run hello.main`, port 8080 |
| [posts](posts/main.blood) | SQLite or PostgreSQL, migrations, transactions and settings | `blood run posts.main -- db migrate`, then `blood run posts.main` (`PORT`) |
| [auth](auth/main.blood) | Bearer tokens, 401 and 403, and a public route | `MEMBER_TOKEN=… ADMIN_TOKEN=… blood run auth.main` (`PORT`) |
| [jobs](jobs/main.blood) | Background threads fed by typed messages, overload and clean shutdown | `blood run jobs.main`, port 8080 |
| [parallel](parallel/main.blood) | One request on several threads, with a deadline and partial results | `blood run parallel.main` (`PORT`) |
| [live](live/main.blood) | Server-sent events to many clients beside typed routes | `blood run live.main` (`PORT`) |
| [engine](engine/main.blood) | The `moskito.net` server without a typed app | `blood run engine.main`, port 9204 |
| [cloudflare](cloudflare/README.md) | One application on Cloudflare Workers and as a native server | `blood run worker.native.main`, or `npm run dev` in `examples/cloudflare` |

`(PORT)` means the port is 8080 unless the `PORT` environment variable says otherwise.
