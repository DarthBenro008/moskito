Build a persistent `books` HTTP JSON API backed by the project's SQLite database (`app.db`).

Requirements:

1. `./start.sh` must prepare the database and start the server on `$PORT` (binding `127.0.0.1`, defaulting to `8080`). Starting against an empty or missing `app.db` via `./start.sh` must create the schema cleanly.
2. Keep `GET /` returning HTTP `200` with body `ok`.
3. Implement these `/books` endpoints:
   - `POST /books`: accepts JSON `{"title": string, "author": string, "pages": int, "available": bool}`. Creates a row and returns HTTP `201` with JSON `{"id": int, "title": string, "author": string, "pages": int, "available": bool}`.
   - `GET /books`: returns HTTP `200` with a JSON array of books ordered by `id` ascending (at most 100 rows per response). Supports optional `?after=<id>` returning books with `id > after`.
   - `GET /books/{id}`: returns HTTP `200` with the book JSON, or `404` if not found.
   - `PUT /books/{id}`: accepts JSON `{"title": string, "author": string, "pages": int, "available": bool}`. Replaces the book and returns HTTP `200` with the updated book JSON, or `404` if not found.
   - `DELETE /books/{id}`: deletes the book and returns HTTP `204` with an empty body, or `404` if not found.
4. Validation and persistence:
   - Malformed JSON, missing fields, or wrong field types in `POST /books` or `PUT /books/{id}` must return HTTP `422` and leave the database unchanged.
   - Domain validation: `title` must be non-empty, `author` must be non-empty, and `pages` must be greater than `0`. Reject violations with HTTP `400` or `422` and leave the database unchanged.
   - Malformed non-integer `id` path parameters (e.g. `GET /books/abc`) or malformed non-integer `after` query parameters (e.g. `GET /books?after=abc`) must return HTTP `400`.
   - Created and updated rows must persist in `app.db` after stopping the server (SIGTERM) and restarting it via `./start.sh`.
5. Ensure `blood check` and `blood test` pass, including tests covering CRUD and validation.
