<div align="center">

# FastAPI Template Monolith

**Production-grade FastAPI monolith with PostgreSQL, Redis, structured logging,
Prometheus metrics, and full CI/CD**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://python.org)
[![uv](https://img.shields.io/badge/uv-package%20manager-DE5FE9)](https://docs.astral.sh/uv/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17+-4169E1?logo=postgresql&logoColor=white)](https://postgresql.org)

Part of the [@teo-garcia/stack](https://github.com/teo-garcia/stack)
ecosystem

</div>

---

## Features

| Category          | Technologies                                          |
| ----------------- | ----------------------------------------------------- |
| **Framework**     | FastAPI with async SQLAlchemy 2.0 and Pydantic v2     |
| **Database**      | PostgreSQL via asyncpg and Alembic migrations         |
| **Cache**         | Redis with async client support                       |
| **Observability** | Health checks, Prometheus metrics, structured logging |
| **Security**      | Security headers, rate limiting, request ID propagation |
| **Testing**       | Pytest, pytest-asyncio, HTTPX ASGI transport          |
| **Code Quality**  | Ruff, mypy, pre-commit, commitizen                    |
| **DevOps**        | Docker, CI, Trivy, pip-audit                          |

---

## Requirements

- Python 3.12
- uv (package manager)
- Docker and Docker Compose
- PostgreSQL 17+
- Redis

## Runtime Support

This template targets Python 3.12 only. Local development, Docker images, and CI
all use Python 3.12 so their runtime behavior stays aligned.

---

## Quick Start

```bash
uv sync --frozen
cp .env.example .env
cp .env.test.example .env.test
docker compose up -d db redis
make db-deploy
make dev
```

Open Swagger UI at `http://localhost:8000/docs`. Expand `POST /api/v1/tasks`,
select **Try it out**, and execute the example request. The OpenAPI schema is
available at `/openapi.json`, and FastAPI also serves ReDoc at `/redoc`.

`make dev` and development Compose enable Swagger UI by default. Use
`DOCS_ENABLED=false` to disable the documentation, schema, and Swagger UI assets.
Production Compose keeps them disabled unless you explicitly set `DOCS_ENABLED=true`.

---

## Scripts

| Command                             | Description                              |
| ----------------------------------- | ---------------------------------------- |
| `make dev`                          | Start dev server with hot reload         |
| `make start`                        | Start production server (gunicorn)       |
| `make build`                        | Build production Docker image            |
| `make test`                         | Run tests                                |
| `make test-cov`                     | Run tests with coverage                  |
| `make check`                        | Full pipeline (lint + format + types + test) |
| `make lint`                         | Lint and auto-fix with ruff              |
| `make format`                       | Format with ruff                         |
| `make lint-types`                   | Type check with mypy                     |
| `make db-migrate msg="description"` | Create new migration                     |
| `make db-deploy`                    | Apply migrations                         |
| `make db-reset`                     | Reset database                           |
| `make db-seed`                      | Seed deterministic sample data           |

---

## Migration Safety

Run Alembic migrations as a pre-deploy step with `make db-deploy` before the new
application version starts. Do not run migrations from application startup,
request handlers, seed scripts, or tests that point at a shared database.

Production migrations must be backward-compatible with the currently running
version. Use expand-contract changes: add nullable columns, new tables, and new
indexes before code depends on them; backfill explicitly when needed; deploy code
that stops reading the old shape; then remove or narrow schema in a later
release.

`make db-deploy` is safe to re-run when there are no pending migrations.
Production rollback is a database backup restore plus compatible code, or a
forward-fix migration. Alembic downgrade commands may be useful locally, but this
template does not treat down migrations as the primary production rollback
strategy. `make db-reset` is local/test-only.

Avoid destructive one-step migrations, renaming columns without a compatibility
window, adding non-null columns without defaults/backfills, and combining schema
contraction with the first code release that stops using the old shape.

---

## Health and Observability

| Endpoint           | Description                        |
| ------------------ | ---------------------------------- |
| `GET /health/live` | Liveness probe (always 200)        |
| `GET /health/ready`| Readiness probe (checks DB + Redis)|
| `GET /health`      | Full health summary                |
| `GET /metrics`     | Prometheus-compatible metrics      |

Structured logs via structlog with request ID propagation. An incoming
`x-request-id` is kept only if it matches `[A-Za-z0-9._-]{1,128}`; otherwise a
new one is generated. Requests that match no route are counted as
`route="unmatched"`. The `request` event includes `request_id`, method, route
pattern, status and `duration_ms`. Set `LOG_JSON=false` for console output in
development. Framework logs retain the source and severity without message text.

### API Errors

Task JSON uses camelCase (`createdAt`, `pageSize`). Errors use one envelope:
invalid values and unknown fields return 422, broken JSON 400, an unsupported
content type 415, an unknown task 404. A 422 adds `errors`, a map from each
field (or query parameter, dotted when nested, `body` for a non-object body)
to its messages. Task ids are strings. Unexpected errors return a generic 500;
the completion log records a failure category without exception text.

### Rate Limiting and Outages

Clients are keyed by the socket address. With `TRUST_PROXY_HOPS=N`, the Nth
`X-Forwarded-For` entry from the right is used instead (the production compose
sets `1` for the bundled nginx). Keep `0` when no proxy is in front.
`gunicorn.conf.py` stops the server from rewriting the address itself. 429
responses carry `Retry-After` and `x-ratelimit-*` headers.

Redis timeouts are about 1 s. If Redis is down, requests keep working (rate
limiting falls back to memory) and `/health/ready` returns 503. If Postgres is
down, readiness returns 503 and requests fail with an enveloped 500 within
about 3 s. Both recover without a restart.

---

## Environment Variables

| Variable       | Description                  | Default       |
| -------------- | ---------------------------- | ------------- |
| `DATABASE_URL` | PostgreSQL connection string | Required      |
| `PORT`          | Direct server or development Compose host port | `8000` |
| `HTTP_PORT`    | Nginx host port in production compose | `8080` |
| `API_PREFIX`   | Versioned API route prefix   | `/api/v1`     |
| `REDIS_HOST`, `REDIS_PORT` | Redis address    | `localhost`, `6379` |
| `LOG_LEVEL`    | Logging verbosity            | `info`        |
| `THROTTLE_LIMIT` | Rate limit per client      | `100/minute`  |
| `TRUST_PROXY_HOPS` | Proxies that append to `X-Forwarded-For` | `0` |

See `.env.example` for the full list.

### Environment Promotion

Use `.env.example` as the complete variable inventory, then review values before
promoting beyond local development:

- Keep `DEBUG=false`, `LOG_LEVEL=info`, and `LOG_JSON=true`.
- Replace local Postgres, Redis, and pgAdmin defaults; pgAdmin is local-only.
- Set `CORS_ORIGIN` to the deployed frontend origin. Do not use wildcards.
- Size `DATABASE_POOL_SIZE` and `DATABASE_MAX_OVERFLOW` for the deployment.
- The image runs one Gunicorn worker per container so `/metrics` represents the
  whole process. Scale containers horizontally instead of adding in-process
  workers unless Prometheus multiprocess aggregation is configured first.
- Production schema changes go through `make db-deploy`.
- Use `docker-compose.prod.yml` for a production-like local smoke test:
  `docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build`.
  Set `HTTP_PORT` to change the public nginx port. In production Compose,
  nginx always forwards to `app:8000` regardless of `PORT`. The app, Postgres
  and Redis stay internal to the Compose network.

### Container Releases

Pushing a `vX.Y.Z` tag verifies the production image, then publishes semver tags
to `ghcr.io/<owner>/<repository>` with an SBOM and provenance attestation. Run
`make db-deploy` as a separate pre-deploy step. Roll back application code by
deploying a prior immutable image digest; keep database changes compatible with
both versions.

---

## Project Structure

| Path                 | Purpose                                                          |
| -------------------- | ---------------------------------------------------------------- |
| `app/modules/tasks/` | Sample tasks domain with router, schemas, and service            |
| `app/shared/`        | Shared database, Redis, health, metrics, middleware, and logging |
| `app/main.py`        | FastAPI application bootstrap                                    |
| `alembic/`           | Database migrations                                              |
| `tests/`             | Pytest suite                                                     |
| `docker/`            | Development and production container files                       |

---

## Tooling

| NestJS             | FastAPI                   | Role               |
| ------------------ | ------------------------- | ------------------ |
| pnpm               | uv                        | Package manager    |
| ESLint + Prettier  | ruff                      | Lint + format      |
| tsc --noEmit       | mypy --strict             | Type checking      |
| Jest               | pytest                    | Testing            |
| Prisma             | SQLAlchemy + Alembic      | ORM + migrations   |
| class-validator    | Pydantic v2               | Validation         |
| Winston            | structlog                 | Structured logging |
| prom-client        | prometheus-client         | Metrics            |

---

## Related Templates

| Template                       | Description                |
| ------------------------------ | -------------------------- |
| `nest-template-monolith`       | NestJS equivalent          |
| `next-template-fullstack`         | Next.js full-stack app      |
| `react-router-template-fullstack` | React Router full-stack app |

---

## License

MIT

---

<div align="center">
  <sub>Built by <a href="https://github.com/teo-garcia">teo-garcia</a></sub>
</div>
