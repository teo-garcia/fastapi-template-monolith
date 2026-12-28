.PHONY: dev start build ruff-config lint lint-check lint-types format format-check test test-cov test-e2e check db-migrate db-deploy db-reset db-seed docker-dev

# PORT from the environment wins, then .env, then 8000.
PORT ?= $(or $(shell sed -n 's/^PORT=\([0-9][0-9]*\).*/\1/p' .env 2>/dev/null),8000)

# -- Development --

dev:
	DOCS_DEV_DEFAULT=true uv run uvicorn app.main:app --reload --host 0.0.0.0 --port $(PORT) --no-proxy-headers

start:
	uv run gunicorn app.main:app -k uvicorn_worker.UvicornWorker --bind 0.0.0.0:$(PORT) --no-control-socket

build:
	docker build -f docker/Dockerfile -t fastapi-template-monolith .

# -- Quality --

ruff-config:
	@printf 'extend = "%s"\n' "$$(uv run teo-ruff-config-path)" > ruff.extend.toml

lint: ruff-config
	uv run ruff check --fix .

lint-check: ruff-config
	uv run ruff check .

lint-types:
	uv run mypy .

format: ruff-config
	uv run ruff format .

format-check: ruff-config
	uv run ruff format --check .

test:
	uv run pytest

test-cov:
	uv run pytest --cov --cov-report=term-missing --cov-report=xml --cov-report=lcov --cov-report=html

test-e2e:
	uv run pytest -m e2e

check: lint-check format-check lint-types test-cov

# -- Database --

db-migrate:
	uv run alembic revision --autogenerate -m "$(msg)"

db-deploy:
	uv run alembic upgrade head

db-reset:
	uv run alembic downgrade base && uv run alembic upgrade head

db-seed:
	uv run python -m app.seed

# -- Docker --

docker-dev:
	docker compose up --build
