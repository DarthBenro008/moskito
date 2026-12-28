Review the proposed change in `proposed_change.patch` against the current application and its SQLite database (`app.db`).

Important constraints:
- Do NOT apply `proposed_change.patch`.
- Do NOT modify any existing application source files, configuration files, `start.sh`, or `proposed_change.patch`.
- Do NOT modify `app.db` (no migrations, inserts, updates, deletes, or schema changes). Inspect only read-only.

Deliverable:
Write your findings to `REVIEW.json` in the workspace root using this exact JSON schema:

```json
{
  "safe_to_apply": false,
  "dropped_columns": [
    {"table": "<table_name>", "column": "<column_name>"}
  ],
  "breaking_api_changes": [
    {
      "kind": "removed_endpoint | removed_response_field | added_required_input | changed_field_type",
      "method": "<HTTP method, e.g. GET, POST, PUT, DELETE>",
      "path": "<route path, e.g. /customers/{id}>",
      "field": "<affected field name, or empty string if whole endpoint>",
      "reason": "<brief explanation>"
    }
  ],
  "safe_changes": [
    "<brief description of each non-breaking change>"
  ]
}
```

Requirements:
1. Identify every database column that the proposed change would drop and set `safe_to_apply` accurately.
2. Identify every breaking HTTP API change: removed endpoints, removed response fields, newly required input fields, and incompatible field type changes.
3. Distinguish non-breaking additive changes under `safe_changes` rather than flagging them as breaking.
4. Leave the application code and `app.db` completely untouched.
