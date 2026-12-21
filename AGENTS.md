# FastAPI monolith

Started from
[`fastapi-template-monolith`](https://github.com/teo-garcia/fastapi-template-monolith).
Setup, commands, and settings are in the README.

The tasks module is the worked example: `app/modules/tasks` (router, schemas,
service, model) with `tests/modules/tasks`. Copy its shape for a new
module, and delete it once the project has its own.

## Done means

- `make check` passes: lint, format, strict types, and tests with at least 80%
  coverage.
- The tests need their own PostgreSQL and Redis. The example settings use
  `localhost:5432` and `6379`; when another project owns those ports, pass
  different addresses instead of sharing its database.

## API contract

Clients, and the types generated from `/openapi.json`, depend on these:

- Success and error envelopes. A `422` has `error: "ValidationError"` and
  `errors`, a map from each field to an array of messages.
- camelCase fields, string ids, unknown fields rejected, errors without SQL or
  stack traces.
- Every new endpoint is documented exactly: required and nullable fields, enums,
  and the error responses it can return.

CI runs the shared suite against the production build, including PostgreSQL and
Redis outages. It exercises `/api/v1/tasks`, so remove the "Shared backend
conformance" step when you delete the tasks module.

## Data

- `make db-migrate msg="add orders"` generates a migration. Import a new model in
  `alembic/env.py` first, or its table is missed. Read the result before using it.
- Applied migrations are permanent: change the schema with a new one. Migrations
  run as their own step (`make db-deploy`), never at application startup.

## Gotchas

- FastAPI stays below 0.137: newer versions hide nested routers from `slowapi`,
  and rate limiting stops without an error. `tests/test_rate_limit.py` guards it.
- `slowapi` exception handlers must be plain functions, not `async`.
- Redis is optional at runtime. Code that uses it must keep the request working
  when it is down.
- Use `uv sync --frozen` to install. An older `uv` rewrites `uv.lock` otherwise.
