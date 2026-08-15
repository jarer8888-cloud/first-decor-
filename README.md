# Customs Document Analyzer

Foundation for a bilingual (Arabic / English) web application that organises the
documents behind an import shipment.

> **Decision support only.** Nothing this system produces is a customs classification,
> valuation, or determination. A responsible customs broker must approve any figure
> before it is used. See [`CLAUDE.md`](CLAUDE.md) for the project rules that enforce this.

**Destination country for V1: Jordan (`JO`) only.** Support is driven by reference data
(`countries.is_supported_destination`), so adding a destination later is a seed change
rather than a code change.

---

## Phase 0 scope

Phase 0 is the foundation. It stores documents and their metadata — it does not
interpret them.

**Included**

- Next.js frontend, Arabic default locale with correct RTL, English secondary
- FastAPI backend, PostgreSQL, Redis, MinIO/S3-compatible storage, Docker Compose
- Authentication with organisation / user / role structure
- Case creation (reference, importer, destination country)
- Document upload for all six document types, with SHA-256 duplicate detection
- Document metadata and integrity verification on download
- Append-only audit log
- Alembic migrations and an automated test suite

**Deliberately not included** (later phases)

OCR · AI document extraction · HS classification · customs valuation · origin analysis ·
risk scoring · tariff rates · PDF reporting

---

## Running with Docker Compose

```bash
cp .env.example .env          # then set SECRET_KEY
docker compose up --build
```

- Web: <http://localhost:3000> (redirects to `/ar`)
- API docs: <http://localhost:8000/docs>
- MinIO console: <http://localhost:9001>

The API container runs `alembic upgrade head` and the country seed on start, so a fresh
clone comes up ready.

> **Note:** the Compose file is authored to spec but has **not** been executed in this
> environment (no Docker daemon was available). The API, web app, migrations, seed,
> tests, and both storage backends were all verified directly — see *Verification
> status* below.

## Running without Docker

Requires PostgreSQL 16 and (optionally) Redis running locally.

```bash
# --- API ---
cd apps/api
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

createdb customs
export DATABASE_URL="postgresql+psycopg://customs:customs@127.0.0.1:5432/customs"
export STORAGE_BACKEND=local LOCAL_STORAGE_DIR=var/documents
export SECRET_KEY="$(openssl rand -hex 32)"

alembic upgrade head
python -m app.seed
uvicorn app.main:app --port 8000

# --- Web (separate shell) ---
cd apps/web
npm install
API_INTERNAL_URL=http://127.0.0.1:8000 npm run dev
```

Open <http://localhost:3000>, create an organisation, then create a case and upload
documents.

## Tests

```bash
cd apps/api
pytest                                    # SQLite, no server needed
TEST_DATABASE_URL="postgresql+psycopg://customs:customs@127.0.0.1:5432/customs_test" pytest
```

The suite builds its schema by running the real Alembic migrations, so every run also
verifies that migrations apply and roll back cleanly.

```bash
cd apps/web && npm run build              # type-checks and builds both locales
```

---

## Architecture

```
Browser ──▶ Next.js (3000) ──▶ FastAPI (8000) ──▶ PostgreSQL
             │  rewrites /api/*                └▶ MinIO / S3   (documents)
             │  ar/en + RTL                    └▶ Redis        (Phase 1 queue)
             └▶ same-origin cookies
```

Decisions worth knowing before changing things:

| Decision | Why |
|---|---|
| Next.js rewrites `/api/*` to FastAPI | The browser stays same-origin, so no CORS and no `SameSite=None` cookie workaround |
| Session is a JWT in an httpOnly cookie | One auth system in the foundation; OIDC can be added later behind the same cookie contract |
| Storage is an interface (`s3` \| `local`) | Tests and Docker-less development run without MinIO |
| Column types stay SQLite-compatible | The suite runs with no database server; Postgres remains the target |
| Enums are `VARCHAR + CHECK` (`native_enum=False`) | Phase 1 can add status values without a Postgres enum migration |
| Duplicate scope is per **case** | The same catalog or datasheet is legitimately reused across shipments |
| Cross-organisation reads return **404** | Existence of another tenant's records is not disclosed |
| Redis is provisioned but unused in Phase 0 | It exists for the Phase 1 extraction queue; no use was invented for it |

### Repository layout

```
apps/api/            FastAPI service
  app/models.py      7 tables: organizations, users, memberships,
                     countries, cases, documents, audit_log
  app/routers/       auth · cases · documents · reference · audit · health
  app/storage.py     storage interface + S3 and local backends
  app/seed.py        country reference data; declares supported destinations
  alembic/versions/  0001_initial_phase_0_schema.py
  tests/             56 tests
apps/web/            Next.js app
  messages/          ar.json (default) · en.json
  src/i18n/          routing · request config · navigation helpers
  src/app/[locale]/  login · register · cases · cases/[caseId]
```

---

## Verification status

Everything below was executed in this environment against **real PostgreSQL 16**,
Redis 7, and an S3-compatible server.

| Checked | Result |
|---|---|
| Migration applies, rolls back, and reapplies on Postgres | pass |
| `alembic check` (models vs. database) | no drift |
| Test suite on PostgreSQL 16 | 56 passed |
| Test suite on SQLite | 56 passed |
| Country seed, and idempotent re-run | 84 countries; `JO` the only destination |
| Health and readiness probes (db · redis · storage) | all `ok` |
| End-to-end: register → case → upload → duplicate → download | pass |
| SHA-256 duplicate rejected within a case (409) | pass |
| Same file accepted in a different case | pass |
| Unsupported destination (`AE`) rejected with supported list | pass |
| Executable upload rejected (415) | pass |
| Download integrity check (hash verified before serving) | pass |
| Arabic filenames preserved verbatim; RFC 5987 round trip | pass |
| Cross-organisation access returns 404 | pass |
| `local` storage backend (incl. path-traversal refusal) | pass |
| `s3` storage backend against an S3-compatible server | pass |
| Web build, both locales, type-check | pass |
| Arabic RTL rendering (computed direction, table layout) | pass |
| Locale switch preserves the current record | pass |
| Docker Compose | **not executed** — no Docker daemon available |

## Next phase

Phase 1 adds document-type classification and structured extraction, writing
append-only extraction records with page and region provenance. It must not weaken any
rule in [`CLAUDE.md`](CLAUDE.md) — in particular, extracted facts stay separate from
analysis, and no model output may be presented as a confirmed classification.
