Extend the existing `tasks` resource in this project by adding a completion action endpoint and a `done` query filter while keeping all existing data and other endpoints unchanged.

Requirements:

1. `./start.sh` must prepare the database and start the server on `$PORT` (both against the existing `app.db` and a fresh database).
2. Completion endpoint:
   - Add `POST /tasks/{id}/complete` taking no request body.
   - If the task exists and is not yet done (`done` is `false`), mark it done (`done: true`), persist the change in `app.db`, and return HTTP `200` with the updated task JSON (`{"id": int, "title": string, "done": true}`).
   - If no task with `{id}` exists, return HTTP `404`.
   - If the task is already done (`done` is `true`), return HTTP `409` and leave the row unchanged.
3. Filtered listing:
   - `GET /tasks` accepts an optional `done` boolean query parameter (`?done=true` or `?done=false`) returning only tasks whose `done` value matches.
   - `done` must combine correctly with the existing optional `after` query parameter (for example, `GET /tasks?done=false&after=2` returns only tasks with `done == false` and `id > 2`, ordered by `id` ascending, up to 100 rows).
   - When `done` is omitted, `GET /tasks` and `GET /tasks?after=<id>` behave as before.
4. Unchanged contracts and data:
   - No database migration is needed; keep the existing schema, applied migrations, and pre-seeded rows in `projects` and `tasks` intact.
   - Keep `GET /` returning `200` with `ok`, and keep all other `/tasks` and `/projects` endpoints and their JSON shapes (`{"id", "title", "done"}` and `{"id", "name", "active"}`) unchanged.
   - Changes must persist in `app.db` across restarts via `./start.sh`.
5. Ensure `blood check` and `blood test` pass, including tests covering `POST /tasks/{id}/complete` and `GET /tasks` filtering by `done` (alone and with `after`).
