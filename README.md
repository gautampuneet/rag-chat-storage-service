# rag-chat-storage-service

FastAPI + Postgres service that stores **chat sessions** and **messages** (including optional JSON `retrieval_context` for RAG-style payloads).

## Stack

- FastAPI, async SQLAlchemy, Alembic
- **API key auth (`X-API-Key`)** only (`API_KEY` in environment)
- **User scoping** via request input: `user_id` in the JSON body for `POST /sessions`, and as a **required query parameter** on list/update/delete session routes and on message routes (must match `chat_sessions.user_id` for authorization)
- Cursor (“keyset”) pagination for sessions and messages
- `slowapi` rate limits (bucketed by API key hash when the header is present, else client IP), structured JSON logs + per-request latency, Docker Compose

## Quick start

```bash
cp .env.example .env
# Set DATABASE_URL and API_KEY.
docker compose up --build
```

Inside Compose, `DATABASE_URL` points at the `postgres` hostname; on the host (Alembic, local uvicorn) use `127.0.0.1:5433` if you map Postgres that way.

The container runs `alembic upgrade head` then uvicorn on port **8000**.

`user_id` is an opaque string (varchar(255)) stored on `chat_sessions`—there is no `users` table yet and no signup API. A gateway or upstream service can mint stable ids (UUIDs, Clerk subjects, etc.).

## Authentication

**API key** is enforced with FastAPI **`APIKeyHeader` + `Security`** (see `app/core/security.py`): the header is still `X-API-Key`, but it is wired through FastAPI so **Swagger UI `/docs` → Authorize** can inject it. Protection is implemented as **route dependencies** on **`GET /`** and **`/api/v1/*`**, not ASGI middleware.

Apply scope:

- **`GET /`** and **`/api/v1/*`** — require a valid key (timing-safe compare to `API_KEY`).
- **`/health/*`**, **`/docs`**, **`/redoc`**, **`/openapi.json`** — no key (health checks and Swagger).

Keys are compared with `hmac.compare_digest`.

## User id in requests

| Endpoint | How `user_id` is passed |
|----------|---------------------------|
| `POST /api/v1/sessions` | JSON body: `user_id`, `title` |
| `GET /api/v1/sessions` | Query: `user_id` (required) |
| `PATCH …/rename`, `PATCH …/favorite`, `DELETE …` | Query: `user_id` (required) |
| `POST/GET …/sessions/{id}/messages` | Query: `user_id` (required) |

The service checks that the session belongs to that `user_id` (403 if it belongs to someone else, 404 if missing/soft-deleted).

## Soft delete

Sessions and messages use **`is_deleted` + `deleted_at`**. Soft delete was intentionally chosen to support auditability and operational recovery while keeping deletion semantics simple for the assignment scope.

Active list/detail paths filter out deleted rows; a deleted session behaves like it **does not exist** for callers (404 / empty lists), including for messages under that session.

## Idempotent message create

`POST …/messages` accepts an optional **`Idempotency-Key`** header. Chat clients retry on timeouts and flaky networks; without idempotency those retries create duplicate user/assistant turns. Here, duplicates are prevented with a **partial unique index** on `(session_id, idempotency_key)` when the key is set and the row isn’t soft-deleted—the implementation stays in-process and does not assume distributed idempotency infrastructure.

## Transactions

Repositories only **flush**; **one commit per HTTP request** happens in the `get_db` dependency (rollback on any exception).

## API sketch

Base path: `/api/v1`.

| Action | Method & path |
|--------|----------------|
| Root metadata | `GET /` |
| Liveness | `GET /health` |
| Readiness (DB ping) | `GET /health/ready` |
| Sessions | `POST/GET /sessions`, rename & favorite, `DELETE /sessions/{id}` (soft) |
| Messages | `POST/GET /sessions/{id}/messages` (optional `Idempotency-Key` on create) |

OpenAPI: `/docs`, `/redoc`.

## Tests

Needs Postgres at `TEST_DATABASE_URL` (default `postgresql+asyncpg://chat:chat@127.0.0.1:5433/chat_storage_test`). Integration tests create/drop tables via metadata; deployable environments use Alembic.

```bash
docker compose up -d postgres
docker compose exec postgres psql -U chat -d postgres -c 'CREATE DATABASE chat_storage_test;'
poetry run pytest
```

Integration tests override `get_db` with a **single** shared `AsyncSession` for isolation/rollback; do not use that setup to assert parallel HTTP invariants (each real request gets its own session and can race safely on the idempotency unique index).

Coverage includes API key enforcement, soft-delete visibility, transactional rollback, idempotent creates (sequential + retry path), validation errors, rate limits, and health checks.

## Configuration highlights

| Variable | Role |
|----------|------|
| `API_KEY` | Required shared secret; header `X-API-Key` |
| `DATABASE_URL` | Async SQLAlchemy URL (`postgresql+asyncpg://…`) |
| `RATE_LIMIT` | `slowapi` limit string, default `100/minute` |
