"""App factory: build the FastAPI app, start the worker, stop it
cleanly on shutdown.

Run it with:
    uvicorn --factory evalforgeservice.main:create_app --host 0.0.0.0 --port 8000

The worker runs in a thread inside the API process by default, so a
single free tier web service runs the whole service. Set
WORKER_ENABLED=0 and run scripts/run_worker.py separately when the
deploy has a second free service for the worker.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import logging,time,uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import __version__
from .api import (
    routes_accounts,
    routes_beta,
    routes_admin,
    routes_dashboard,
    routes_commercial,
    routes_legal,
    routes_leaderboard,
    routes_public,
    routes_review,
    routes_runs,
)
from .api.deps import AppState, get_state
from .config import Settings, settings as default_settings
from .worker import Worker
from .observability import configure_logging
log=logging.getLogger("evalforge.http")


@asynccontextmanager
async def lifespan(app: FastAPI):
    state: AppState = app.state.app_state
    if state.admin_key_plaintext:
        print(
            "evalforgeservice admin key (save it now, it is never "
            f"shown again): {state.admin_key_plaintext}"
        )
    if state.settings.worker_enabled:
        worker = Worker(
            state.settings, state.database, state.vault,
            state.judge_service, name=state.settings.worker_name,
        )
        state.worker = worker
        worker.start()
        print(f"evalforgeservice worker started ({worker.name})")
    yield
    if state.worker is not None:
        state.worker.stop()
        print("evalforgeservice worker stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app for these settings. Tests pass their own
    settings with a throwaway database."""
    configure_logging((settings or default_settings).log_level)
    app_state = AppState(settings or default_settings)
    app = FastAPI(
        title="evalforgeservice",
        version=__version__,
        description="Live LLM evaluation and red teaming, as a public "
        "service. Models under test are BYOK, the judge runs on the "
        "service keys behind a daily cap.",
        lifespan=lifespan,
    )
    app.state.app_state = app_state
    app.dependency_overrides[get_state] = lambda: app_state
    app.include_router(routes_public.router)
    app.include_router(routes_runs.router)
    app.include_router(routes_leaderboard.router)
    app.include_router(routes_review.router)
    app.include_router(routes_admin.router)
    app.include_router(routes_commercial.router)
    app.include_router(routes_accounts.router)
    app.include_router(routes_dashboard.router)
    app.include_router(routes_legal.router)
    app.include_router(routes_beta.router)

    @app.exception_handler(RequestValidationError)
    async def validation_errors(request: Request, exc: RequestValidationError):
        # Never echo submitted values back: pydantic errors carry the
        # raw input (passwords, provider keys, tokens) and a ctx that
        # can embed it too. Keep only where and what failed.
        detail = [
            {key: error[key] for key in ("type", "loc", "msg") if key in error}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        started=time.monotonic(); request_id=uuid.uuid4().hex
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > 1_000_000:
            response = JSONResponse(status_code=413, content={"detail": "request body too large"})
        else:
            response = await call_next(request)
        log.info("http_request",extra={"event":"http_request","request_id":request_id,"method":request.method,"path":request.url.path,"status":response.status_code,"duration_ms":round((time.monotonic()-started)*1000,2)})
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("X-Request-Id", request_id)
        csp = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path in ("/docs", "/redoc"):
            # FastAPI Swagger and ReDoc load their pinned UI assets
            # from jsDelivr. Allow that one origin only on docs pages,
            # otherwise the strict site CSP leaves the page blank.
            csp = "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; font-src 'self' data: https://cdn.jsdelivr.net; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        response.headers.setdefault("Content-Security-Policy", csp)
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(
        "evalforgeservice.main:create_app",
        factory=True,
        host="0.0.0.0",
        port=8000,
    )


if __name__ == "__main__":
    main()
