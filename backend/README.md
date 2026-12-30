# Accord backend

From the repository root with uv installed, run

```sh
cd backend
uv sync --locked
uv run alembic upgrade head
uv run uvicorn main:app --reload
```

Open http://127.0.0.1:8000/docs or GET /health. Run `uv run python -m pytest -q` from backend for the isolated SQLite scenario with mocked Supabase authentication.

The default database is ./accord.db. To use PostgreSQL, export DATABASE_URL with a postgresql+asyncpg:// URL before both migration and startup. Export SUPABASE_URL (HTTPS project URL) and SUPABASE_ANON_KEY in the server shell for live authentication. Use --env-file .env with uv run to load local settings.

For GET /orders and GET /dashboard/overview send Authorization: Bearer <access-token> and X-Organization-ID: <organization-uuid>. A trusted administrator must first provision an organizations row and a memberships row linking the Supabase user UUID to that organization. Migrations create no accounts or sample records.

Both routes accept status, as_buyer and as_seller. Set exactly one flag true to narrow direction. Equal flags include both directions. Overview returns ongoing and fulfilled counts plus fulfilled_order_values keyed by currency as decimal strings. Delivered and completed count as fulfilled. Cancelled orders count toward neither group. These are initial contracts for frontend review.

For the local Supabase configuration use a Git-ignored backend/.env with DATABASE_URL (postgresql+asyncpg session pooler URI with ssl=verify-full), SUPABASE_URL and SUPABASE_ANON_KEY (publishable key). From backend run

```sh
uv run --env-file .env uvicorn main:app --reload
TEST_SUPABASE=1 uv run --env-file .env python -m pytest tests/test_supabase.py
```

The opt-in test checks live invalid-token rejection and uses a synthetic identity for catalog operations inside a rolled-back transaction. Regular tests use SQLite.

For the Mumbai session pooler, set PGSSLROOTCERT=supabase-ca.pem in backend/.env and save the Supabase database CA certificate as backend/supabase-ca.pem. Run commands from backend so the relative certificate path resolves.
