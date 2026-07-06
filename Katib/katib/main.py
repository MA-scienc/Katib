"""Katib service – FastAPI entry point."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from katib.config import settings

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Katib",
    version="0.1.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
from katib.api.routes import router as api_router  # noqa: E402

app.include_router(api_router)


# ---------------------------------------------------------------------------
# Startup / Shutdown
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def _startup() -> None:
    logger.info("Katib service starting up")


@app.on_event("shutdown")
async def _shutdown() -> None:
    from katib.app_state import close_notes_deps

    await close_notes_deps()
    logger.info("Katib service shutting down")
