# PayRecon – AI Payment Reconciliation

PayRecon is a multi-tenant SaaS app that reconciles a company's internal payment records against bank
statements and payment-gateway reports. It imports CSV/Excel files, cleans and normalises them, matches
transactions with five strategies, flags discrepancies, highlights unusual transactions with an
Isolation Forest, and exports reconciliation reports.

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS v4, shadcn-style components, Recharts |
| API | FastAPI, Pydantic v2, OAuth2 password flow + JWT access/refresh tokens |
| Data | PostgreSQL (SQLite for zero-setup local dev/tests), SQLAlchemy 2.0, Alembic |
| Jobs | Celery + Redis (optional; falls back to FastAPI BackgroundTasks) |
| Processing / ML | Pandas, Pandera (data-quality checks), RapidFuzz, scikit-learn (Isolation Forest) |
| Storage | Local disk or any S3-compatible store (MinIO, AWS S3) |
| Tests / Deploy | Pytest, Docker, docker-compose |

## Architecture

```
React SPA ──► FastAPI (/api/v1)
               ├─ auth / RBAC (admin · finance_manager · analyst)
               ├─ services: import → matching engine → reconciliation → anomaly → reports → audit
               │            notifications (run finished/failed, imports with invalid rows)
               ├─ repositories: every query scoped by org_id (tenant isolation)
               └─ tasks: Celery worker (or in-process background tasks)
PostgreSQL ◄─┘        Redis (broker)        Object storage (uploaded files)
```

### How matching works (`app/services/matching_engine.py`)

The engine is pure Python with no database access, which keeps it easy to unit-test. Each pass only
sees the records that earlier passes left unmatched:

| Pass | Rule | Confidence |
|---|---|---|
| Exact | same normalised reference **and** amount | 1.00 (0.85 if dates are outside tolerance → date mismatch) |
| Reference | same reference, amount differs → amount mismatch | 0.70 |
| Composite | same amount, within date window, description similarity ≥ threshold | 0.75–0.95 |
| Amount + date | same amount within window, and the only candidate on **both** sides | 0.50–0.70 |
| Fuzzy | amount within tolerance, within window, similar description (only if tolerance > 0) | ≤ 0.60 |

Records still unmatched at the end become *missing in bank* or *missing in internal*. If an identical
record already exists on the same side, the leftover is reported as a *duplicate* instead.

**Import validation:** parsing turns raw text into typed values (dates in a dozen formats, `₹1,234.00`,
`(500)`, `DR`/`CR`). A Pandera schema then checks every cleaned row: the date is plausible, the amount is
non-zero and fits `NUMERIC(18,2)`, and the currency is a 3-letter ISO code. Rows that fail are skipped
and reported with their row number, and the rest of the file is still imported.

**Engineering rules followed:** money is `Decimal`/`NUMERIC(18,2)` everywhere (never float); each
reconciliation run's results are written in one DB transaction; re-uploading an identical file is
rejected (SHA-256 checksum); sensitive actions are written to `audit_logs` in the same transaction as the
change; the ML model only *flags* transactions and never changes records.

## Run locally (no Docker)

```bash
# Backend
cd backend
python -m venv .venv && .venv\Scripts\activate      # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env                              # optional – without it SQLite is used
uvicorn app.main:app --reload                       # http://localhost:8000/docs

# Sample data with deliberate discrepancies
python scripts/generate_sample_data.py --rows 500 --out sample_data

# Frontend
cd ../frontend
npm install
npm run dev                                         # http://localhost:5173
```

Then register an organisation. Upload `sample_data/internal_ledger.csv` as **Internal ledger** and
`sample_data/bank_statement.csv` as **Bank statement**, then start a reconciliation run.

## Run with Docker

```bash
docker compose up --build
# API: http://localhost:8000/docs   UI: http://localhost:3000
```

## Tests

```bash
cd backend
pytest -q
```

The 33 tests cover:

- The matching engine: every pass, duplicates and one-to-one matching.
- File parsing: Indian/European date formats, debit/credit columns, `(1,234.00)` and `DR`/`CR` notation.
- Pandera row checks.
- The full API flow, including exports, notifications, tenant isolation and role-based access.

Tests use a throwaway SQLite database by default. To run them against PostgreSQL, as CI does, point
`TEST_DATABASE_URL` at an empty database (its tables are dropped and recreated):

```bash
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/payrecon_test pytest -q
```

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` · `/auth/login` · `/auth/refresh` | Organisation sign-up, login, token refresh |
| GET | `/auth/me` | Current user |
| GET/POST/PATCH | `/organizations/users` | Team management (admin) |
| GET/POST | `/bank-accounts` | Registered bank accounts |
| POST | `/statements/upload` | Upload CSV/Excel (bank / internal / gateway) |
| GET | `/statements` | Upload history |
| POST | `/reconciliation/run` | Start a run (date range, tolerances, anomaly detection) |
| GET | `/reconciliation/{id}` | Run status and totals |
| GET | `/transactions/matched` · `/transactions/unmatched` | Match results |
| PATCH | `/transactions/matches/{id}` | Confirm or reject an automatic match |
| GET/PATCH | `/discrepancies` | Investigate and resolve discrepancies |
| GET | `/analytics/overview` · `/analytics/trends` | Dashboard data |
| GET | `/reports/export?run_id=&format=xlsx\|csv` | Download report |
| GET | `/audit-logs` | Audit trail (admin) |
| GET/POST | `/notifications` · `/notifications/{id}/read` · `/notifications/read-all` | In-app notifications (bell in the header) |

## Database migrations

The schema is managed by Alembic; `alembic/versions/0001_initial_schema.py` creates every table.

- **Docker** runs `alembic upgrade head` before starting the API, with `AUTO_CREATE_TABLES=false`.
- **Local dev** creates tables on startup (`AUTO_CREATE_TABLES=true`), so no setup is needed. If you later
  switch such a database to migrations, run `alembic stamp head` once.
- **Changing a model**: `alembic revision --autogenerate -m "describe change"`, review the file, then
  `alembic upgrade head`. CI fails if the models and migrations drift apart (`alembic check`).

## Roadmap ideas
- Many-to-one matching (one bank credit settling several invoices)
- Bank feed integrations (Account Aggregator / Plaid sandbox)
- Scheduled reconciliations and email digests (Celery beat)
