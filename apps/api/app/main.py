"""FastAPI application entrypoint.

Phase 0 foundation: authentication, organisations, cases, document upload, audit.
No extraction, classification, valuation, or analysis lives here — see CLAUDE.md.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.config import get_settings
from app.routers import audit, auth, cases, documents, health, reference

DESCRIPTION = """
Foundation API for the Customs Document Analyzer.

**Decision support only.** No value returned by this API is a customs classification,
valuation, or determination. Phase 0 stores documents and their metadata; it does not
interpret them.
"""


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Customs Document Analyzer API",
        description=DESCRIPTION,
        version="0.1.0",
        # The browser reaches the API through the Next.js proxy (same origin), so no
        # CORS middleware is required. Adding one would only widen the surface.
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(reference.router)
    app.include_router(cases.router)
    app.include_router(documents.router)
    app.include_router(audit.router)

    return app


app = create_app()
