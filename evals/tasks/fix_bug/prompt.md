Users reported two bugs in the `tickets` HTTP API of this project:

1. Filtered pagination loops: when calling `GET /tickets` with both `status` and `after` query parameters (for example `GET /tickets?status=open&after=2`), the endpoint still returns tickets with `id <= 2` instead of only matching tickets with `id > after`.
2. Status updates are lost: when updating a ticket with `PUT /tickets/{id}`, a new `status` value is ignored — both the response and subsequent `GET /tickets/{id}` calls still return the old status.

Requirements:

1. `./start.sh` must prepare the database and start the server on `$PORT`.
2. Reproduce both failures, identify the root causes, and fix both bugs.
3. Add regression tests in the project's test suite that fail on the original buggy implementation and pass after your fix.
4. Keep all existing endpoints, response shapes, status codes, and persistence behavior working across restarts via `./start.sh`.
5. Ensure `blood check` and `blood test` pass.
