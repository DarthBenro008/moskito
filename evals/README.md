# Moskito vs Plain Blood Agent Evals

Fair, reproducible evaluation harness measuring whether coding agents complete backend tasks more reliably or cheaply with **Moskito** than with **plain Blood** (`http` + `sql.sqlite`).

## Design

- **Two arms, one variable:** both arms use the same Blood toolchain (`0.0.25`), model (`claude-haiku-5-5` by default), tool set (`Bash,Read,Edit,Write,Glob,Grep`), time/turn budgets, starting SQLite data, Blood guide access, and an `AGENTS.md`/`CLAUDE.md` of matching length and structure (`moskito new`'s own files in Arm B; a plain-Blood equivalent without mentioning Moskito in Arm A). Prompts are word-for-word identical except for one short paragraph listing available tools.
- **Shared server contract:** neither arm is required to auto-migrate inside the HTTP server. Every starting project provides `./start.sh` with the contract: `./start.sh` prepares the database and starts the server on `$PORT`. All hidden graders use only `./start.sh`, live HTTP (`127.0.0.1:18900–18999`), and SQLite inspection.
- **Five tasks:**
  1. `crud`: build persistent `/books` CRUD with schema (`422`), domain (`400`/`422`), and parameter (`400`) validation, pagination, persistence across SIGTERM restarts, and tests.
  2. `add_field`: add required `priority` (`1..=5`) + forward migration to an unfamiliar two-resource app (`projects` + `tasks`) with a pre-seeded `app.db`, preserving all existing rows and `/projects`.
  3. `fix_bug`: reproduce and fix two seeded bugs in `tickets` (filtered pagination ignoring `after`; `PUT` dropping `status`) and add regression tests verified by running them against the original buggy code.
  4. `review_change`: inspect `proposed_change.patch` against the app and `app.db` read-only and write objective findings to `REVIEW.json` without touching code or data.
  5. `add_action` (held-out): reuse `add_field`'s starting app and seeded `app.db` to add `POST /tasks/{id}/complete` (`200`/`404`/`409`) and an optional `done` boolean filter on `GET /tasks` combined with `after`, without migrations or breaking other endpoints. No new feature targets it. It was specified while the features for tasks 2 to 4 were being written, by the same author, so it is not a blind test. A guide line showing how to return a 409, written after the task, was removed before the first run.
- **Isolation:** each run executes in a Linux mount + PID + network namespace (`unshare --mount --pid --net --fork --mount-proc`) over a fresh temporary workspace at `/workspace` with `SHELL=/bin/bash`. Outbound internet is provided by `/usr/bin/slirp4netns --configure --mtu=65520 --disable-host-loopback` (with a private read-only `/etc/resolv.conf` pointing to `10.0.2.3`) that starts before the agent via `--ready-fd` and exits with the sandbox via `--exit-fd`; concurrent runs have separate loopback interfaces and cannot reach host `127.0.0.1` or each other's servers. `/root`, `/tmp`, `/var/tmp`, `/home`, `/dev/shm`, `/eval-bin`, the repository, `evals/`, graders, the other arm, and user settings/memory are hidden behind `tmpfs`. Only `/root/.blood`, `/root/.local/share/claude`, `/root/.claude/.credentials.json` (read-only bind mount, never copied or printed), and an ephemeral `overlayfs` over `/root/.cache/blood` are mounted. `MOSKITO_CACHE` is set to `/tmp/moskito-cache` (per-run `tmpfs`), so runs never share builds. When `EVAL_BUSY_BIN` is unset, `/eval-bin/blood` is a plain `exec nice -n 15 /root/.blood/bin/blood "$@"` wrapper and no queueing paths exist inside the sandbox; when `EVAL_BUSY_BIN` is set, heavy `blood` invocations (`check`, `build`, `test`, `run`, `lint`, `bench`, `profile`) route through `busy` and the union of wait intervals is excluded from timeouts and reported active wall time.
- **Accounting:** every run is appended to `runs.jsonl` (resumable by `run_id`). Timeouts, crashes, and failed checks count as failures and keep their tokens; only zero-token API/infrastructure errors are recorded as `infra_error` and retried.

## Commands

Verify mount/PID/network isolation (including host-loopback blocking, concurrent port binding, and outbound HTTPS) for both arms:

```sh
python3 evals/harness.py check-isolation
```

Run the verification test suite (isolation, scrubbing, metrics/report, starter lint + `./start.sh` parity, and known-good + known-bad validation for all five graders across both arms):

```sh
python3 evals/tests/test_evals.py -v
```

Run the full 50-run benchmark (5 tasks × 2 arms × 5 trials, at most 2 concurrent agents):

```sh
python3 evals/harness.py run \
  --tasks crud,add_field,fix_bug,review_change,add_action \
  --arms plain,moskito \
  --trials 5 \
  --model claude-haiku-5-5 \
  --concurrency 2 \
  --moskito-root . \
  --out-dir evals/results/latest
```

Re-render `report.md` and `summary.json` from any `runs.jsonl`:

```sh
python3 evals/harness.py report evals/results/runs.jsonl
```

Override the Moskito checkout or prebuilt binary with `--moskito-root <path>` / `--moskito-bin <path>`, and the model with `--model <id>`.

## Results on existing apps (`18573cb`, `claude-haiku-5-5`, December 2026)

Raw records: [40 runs](results/existing-app.jsonl). Tokens are totals, cached input included. Two agents ran at a time and nothing else ran on the machine. Every run passed.

| Task | Arm | Median tokens | Range | Median turns | Median time |
| --- | --- | ---: | ---: | ---: | ---: |
| Add an action and a filter | plain | 1,190,184 | 488,052–2,389,258 | 28 | 214 s |
| Add an action and a filter | moskito | 459,158 | 385,249–1,153,634 | 20 | 192 s |
| Add a field | plain | 814,566 | 335,804–1,735,837 | 24 | 191 s |
| Add a field | moskito | 408,388 | 265,369–453,649 | 15 | 173 s |
| Fix two bugs | plain | 316,833 | 245,957–417,109 | 20 | 170 s |
| Fix two bugs | moskito | 291,313 | 187,827–323,964 | 16 | 196 s |
| Review a risky change | plain | 200,631 | 171,475–397,764 | 11 | 121 s |
| Review a risky change | moskito | 201,483 | 174,956–248,571 | 10 | 136 s |

The goal in the [PRD](../docs/PRD.md) (25% fewer tokens on changes to an unfamiliar project) is met for the two features (61% and 50% fewer) and missed for fixing bugs (8% fewer) and reviewing (no difference). The ranges overlap in every row. An exact rank test gives p = 0.06 for each of the two features, 0.31 for the bugs and 0.84 for the review, so the last two show nothing.

How to read this:

- **Moskito was changed for three of these tasks.** In the first round below it lost all three. From those transcripts came `generate field`, `review`, `call --fresh` and a shorter `AGENTS.md`. These rows show that the changes work on the tasks they were made for, and less about other tasks.
- **`add_action` is the check on that**, with the reservation in its description above. In the transcripts we read, plain agents spent many turns looking up how a failure becomes a status and how a query parameter is read. A Moskito project has an example of the first in `app/database.blood`, including a 409.
- **The two rounds cannot be compared with each other.** The first ran on a busy machine with a shared network, so the drop for either arm is not all due to Moskito.
- **One run was counted wrong at first**, in Moskito's favour. An agent that a background command wakes up again reports its usage in parts, and only the last part was read (56,590 instead of 1,153,634 tokens). All 40 runs were counted again from their transcripts and only that one changed. The first round has no such run.
- **`fix_bug` and `review_change` leave little to save.** The apps are small, so reading them is most of the cost in both arms. In `fix_bug`, four of five Moskito agents used `moskito call --fresh`, and all five still started a server by hand to check `./start.sh`.

## First round (`d8ec173`, `claude-haiku-5-5`, December 2026)

Raw records: [40 main runs](results/runs.jsonl), [10 repeated reviews](results/review-repaired.jsonl), [1 extra run](results/fix-bug-extra.jsonl). Tokens are totals, cached input included, of the runs that passed.

| Task | Arm | Passed | Median tokens | Range | Median build queue |
| --- | --- | ---: | ---: | ---: | ---: |
| Build a CRUD API | plain | 5/5 | 4,049,375 | 3,144,482–4,539,151 | 133 s |
| Build a CRUD API | moskito | 5/5 | 500,023 | 244,108–803,053 | 24 s |
| Add a field to an existing app | plain | 4/5 | 894,089 | 738,071–1,231,459 | 212 s |
| Add a field to an existing app | moskito | 5/5 | 959,528 | 622,353–1,516,884 | 791 s |
| Fix two bugs | plain | 5/5 | 246,777 | 228,338–429,483 | 302 s |
| Fix two bugs | moskito | 5/5 | 362,020 | 289,194–439,641 | 178 s |
| Review a risky change | plain | 5/5 | 223,532 | 149,207–226,931 | 0 s |
| Review a risky change | moskito | 5/5 | 249,797 | 131,222–717,461 | 54 s |
| Review, before the repair | plain | 5/5 | 264,205 | 71,423–380,144 | 0 s |
| Review, before the repair | moskito | 5/5 | 312,671 | 227,253–881,396 | 0 s |

Moskito costs 88% fewer tokens for a new CRUD API, where every Moskito run was below every plain one. It costs more on the three tasks that work on an existing app, so the goal in the [PRD](../docs/PRD.md) (25% fewer on changes to an unfamiliar project) is missed. In those tasks agents often read the framework's source in `vendor/`, because the generated `AGENTS.md` did not say how to review a change.

What went wrong, so you can judge the numbers:

- **Agents shared one network.** Two ran at a time, and in at least two Moskito `fix_bug` runs one got answers from the other's server and spent turns on that. Each run has had its own network since.
- **The machine was busy.** Builds queued behind other work. Queue time does not count towards the timeout, but agents noticed stalled commands and spent turns on them. In `add_field` the Moskito runs queued much longer than the plain ones, so read nothing into that row.
- **The one failure is a timeout** of a plain `add_field` run whose agent waited in a loop that could not end. It says little about plain Blood.
- **Timings are not published.** `wall_time_s` is wrong when an agent runs several commands at once: their queue times are added up, and some runs show 0 seconds.
- **The review task was repaired and repeated** after these runs. Its proposed change used the reserved word `region` as a field, so it did not compile in either arm. Both rounds are in the table.
- **A login expired** during the first attempt. Its 72 starts without a result are left out, and so is one Moskito `add_field` run that it cut off. That run was repeated.
- **One extra plain `fix_bug` run** (653,934 tokens, passed) finished in a queue that was being shut down after the task had moved to another one. It is not in the table.

## Threats to validity and exclusions

- **Small sample size (`n = 5`):** exact 95% binomial CIs are wide (`5/5` is `48–100%`, `4/5` is `28–99%`). Five runs per cell detect large systematic differences and clear cost shifts, not small completion-rate deltas.
- **Arm-specific advantages:**
  - `crud` requires HTTP `400` on malformed numeric path parameters (`/books/abc`), which Moskito provides via `moskito.StrictParams` while plain Blood must wrap `Root.Http.App` (documented in plain Blood's `AGENTS.md`). This mirrors PRD section 4.2 directly.
  - `moskito generate resource` scaffolds `books` CRUD directly in Arm B, which is the core intended workflow being evaluated.
  - Both arms receive the same pre-warmed Blood package cache (via per-run `overlayfs`), while `MOSKITO_CACHE` starts empty on every run, slightly penalizing Arm B's first `moskito inspect`/`check` wall time.
- **Excluded from scope:** PostgreSQL tasks (SQLite only to keep runs self-contained without external services), multi-file refactoring across large repositories, authentication/authorization, background job queues, and non-Claude agent CLIs (only the `claude` adapter is implemented).
