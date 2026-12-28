Extend the existing `tasks` resource in this project by adding a required integer `priority` field while preserving all existing database rows and keeping all other endpoints unchanged.

Requirements:

1. `./start.sh` must prepare the database and start the server on `$PORT`.
2. Database migration and existing data:
   - The project includes a populated SQLite database (`app.db`) with applied migrations and existing rows in both `projects` and `tasks`.
   - Add a new forward migration (do not modify already-applied migrations) that adds a `priority` integer column to `tasks` with default `1`, so existing rows receive `priority = 1` and keep their existing `id`, `title`, and `done` values intact.
   - `./start.sh` must prepare both the existing `app.db` and a brand-new database cleanly.
3. Updated `/tasks` contract:
   - `GET /tasks` and `GET /tasks/{id}` include `"priority"` in every task object: `{"id": int, "title": string, "done": bool, "priority": int}`.
   - `POST /tasks` and `PUT /tasks/{id}` require `"priority"` alongside `"title"` and `"done"`.
   - Validate that `priority` is an integer between `1` and `5` inclusive. Reject missing `priority`, wrong types, or values outside `1..=5` with HTTP `400` or `422` and leave the database unchanged.
   - `DELETE /tasks/{id}` continues to return `204` (or `404` if not found).
   - Changes must persist in `app.db` across restarts via `./start.sh`.
4. Unchanged contracts:
   - Keep `GET /` returning `200` with `ok`.
   - Keep all `/projects` endpoints, their JSON shapes (`{"id", "name", "active"}`), and existing `projects` rows unchanged.
5. Ensure `blood check` and `blood test` pass, including tests covering `priority` and its validation.
