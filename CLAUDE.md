# Customs Document Analyzer — Project Rules

This file governs all work in this repository. Read it before changing code.

The application helps customs brokers, importers, and compliance staff organise the
documents behind an import shipment. **It is decision support. It is not a customs
authority, a legal opinion, or a filing system.** Every rule below exists because
getting this wrong has real consequences for a real importer.

---

## 1. Never invent customs information

If a value is not present in a source document, in a seeded reference table, or in an
explicit user input, **it does not exist**. Leave it `NULL` and say so.

- Do not guess an HS code, a duty rate, a country of origin, an Incoterm, an exchange
  rate, a tariff schedule, or a legal requirement.
- Do not fill a gap with a plausible-looking default. A missing invoice number is
  `NULL` and a finding — never `"INV-0001"`.
- Do not hardcode tariff rates, duty percentages, or HS descriptions into source code
  or test fixtures presented as real. Reference data arrives through seeds or a
  licensed source, is versioned, and is attributed.
- If asked to produce a customs fact you cannot source, say you cannot source it.

Fabricated customs data is worse than absent customs data, because absent data is
visibly absent and fabricated data is not.

## 2. Separate extracted facts from analysis

Two different kinds of information, never mixed in one field or one table:

- **Extracted facts** — what a document literally says. Immutable, attributable to a
  document, page, and region. Stored in extraction/mention tables.
- **Analysis** — anything derived, inferred, computed, scored, or suggested. Stored in
  analysis/finding/suggestion tables, always with the ruleset or model version that
  produced it.

A derived value never overwrites an extracted one. If analysis concludes the invoice
total is wrong, the extracted total stays as extracted and a **finding** records the
disagreement. The document is the record; our opinion about it is not.

## 3. Preserve original document evidence

- The uploaded file is immutable. Never rewrite, normalise, re-compress, or delete an
  original in place. Corrections are new records, not edits.
- Retain the SHA-256 of every upload and verify it on retrieval.
- Extractions are append-only. Re-running produces a new row and marks the old one
  superseded; it never mutates history.
- User corrections are recorded as overrides with actor, timestamp, and prior value —
  never as a silent overwrite.

## 4. Every derived value must be traceable to its source

No derived value ships without a provenance chain back to a specific document, page,
and region — or to a named reference table row and version.

Any product, finding, valuation, or classification must be able to answer
**"where did this come from?"** with a link a human can click and check. If a value
cannot carry that chain, it does not belong in the system yet. Provenance is not a
feature to add later; it is the reason the data model looks the way it does.

## 5. Never present an AI suggestion as a confirmed customs classification

- Model output is a **suggestion**, labelled as such, everywhere it appears: API field
  names, database columns, and UI.
- `hs_code_source` distinguishes `stated` (the document said it), `suggested` (a model
  proposed it), and `confirmed` (a human accepted it). A `suggested` value must never
  be rendered, exported, or transmitted in a way that reads as `confirmed`.
- Confidence scores are shown, never hidden. A high score is not a confirmation.
- Never let a suggestion silently populate a field that downstream code treats as fact.

## 6. Human approval is required before any customs decision

No classification, valuation, origin determination, or declaration figure leaves this
system as authoritative without an explicit human approval recorded against a named
user. There is no auto-approve, no "high confidence bypass", no threshold above which
the system decides for itself.

Exports and reports state plainly that content is unverified decision support unless a
human has approved it, and identify who approved what and when.

---

## Current phase

**Phase 0 — foundation. Jordan (`JO`) is the only supported destination.**

Phase 0 deliberately contains **no** OCR, no AI extraction, no HS classification, no
valuation, no origin analysis, no risk scoring, no tariff data, and no PDF reporting.
Do not add them here. If a change requires one of those, it belongs to a later phase —
say so rather than building a partial version.

`documents.status` only ever holds `uploaded` in Phase 0. The remaining enum values
exist so Phase 1 needs no migration.

## Architecture conventions

- **Monorepo.** `apps/api` (FastAPI + SQLAlchemy 2 + Alembic), `apps/web` (Next.js
  App Router + TypeScript).
- **Postgres is the target database.** Column types stay SQLite-compatible
  (`sa.Uuid`, `JSON().with_variant(JSONB)`) so tests can run without a server, but
  Postgres is what production and CI use.
- **Enums** use `native_enum=False` **plus `create_constraint=True`** (see `_enum()` in
  `app/models.py`), giving VARCHAR + CHECK. Both flags are required: SQLAlchemy defaults
  `create_constraint` to `False`, which silently leaves an unvalidated VARCHAR. Adding a
  value later is a constraint change rather than a Postgres enum migration.
- **Multi-tenancy is mandatory.** Every case, document, and audit row is scoped to an
  organisation. Every query filters by the caller's organisation. A cross-organisation
  read returns **404, not 403** — existence itself is not disclosed.
- **The browser never calls the API cross-origin.** Next.js rewrites proxy `/api/*` to
  FastAPI, keeping cookies same-origin.
- **Storage is an interface.** `s3` (MinIO/S3) in Compose, `local` (filesystem) for
  tests. Never call `boto3` directly outside `app/storage.py`.
- **Extending to a new destination country is a seed row**, not a code change. Never
  hardcode `"JO"` in business logic — read `countries.is_supported_destination`.

## Bilingual rules

- **Arabic is the default locale**; English is secondary. Both are first-class.
- Layout uses **CSS logical properties** (`margin-inline-start`, not `margin-left`) so
  RTL works without mirrored stylesheets. Never hardcode `left`/`right` for layout.
- User-facing text lives in `apps/web/messages/{ar,en}.json`. No hardcoded UI strings.
- Reference and user-facing domain data carries both languages (`name_ar`, `name_en`).
  Arabic source text is preserved verbatim, never transliterated in place.

## Testing

- Every API route has at least one test. Every rule with a stable code (later phases)
  gets a unit test.
- Tests must cover **organisation isolation** and **duplicate rejection** — these are
  the two failure modes that leak or corrupt customs data.
- `cd apps/api && pytest`. Tests run against Postgres when `TEST_DATABASE_URL` is set,
  otherwise SQLite.

## Audit

Every state change writes an `audit_log` row: actor, organisation, action, entity, and
before/after where meaningful. Authentication events are audited. If a change is worth
making, it is worth recording who made it.
