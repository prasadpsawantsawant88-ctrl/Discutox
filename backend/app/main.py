"""DISCUTOX FastAPI application."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.routes import api
from .core.config import APP_NAME, APP_VERSION, FRONTEND_DIST, env
from .core.logging_setup import setup_logging
from .core.services import build_state

log = logging.getLogger("discutox")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(env("DISCUTOX_LOG_LEVEL", "INFO"))
    state = getattr(app.state, "discutox", None) or build_state()
    app.state.discutox = state
    removed = state.db.apply_retention(state.settings().retention_days)
    if removed:
        log.info("retention removed %d conversations", removed)
    await state.check_searxng()
    if state.router.configured:
        asyncio.create_task(state.router.discover())
    log.info("%s %s ready (SearXNG reachable: %s, Gemini configured: %s)", APP_NAME, APP_VERSION,
             state.searx_ok, state.router.configured)
    yield
    for task, ev in list(state.runs.values()):
        ev.set()
        task.cancel()


def create_app(state=None) -> FastAPI:
    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan,
                  docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    if state is not None:
        app.state.discutox = state

    allowed_hosts = [h.strip() for h in env("DISCUTOX_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts + ["testserver"])
    dev_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
    app.add_middleware(CORSMiddleware, allow_origins=dev_origins, allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def security(request: Request, call_next):
        # Block cross-site requests from other websites to this local API (CSRF / DNS rebinding defence).
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin:
                host = urlsplit(origin).hostname or ""
                if host not in ("127.0.0.1", "localhost") and host not in allowed_hosts:
                    return JSONResponse({"detail": "Cross-origin request blocked."}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if not request.url.path.startswith("/api/docs"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; connect-src 'self'; font-src 'self' data:; frame-ancestors 'none'")
        return response

    app.include_router(api)

    if FRONTEND_DIST.exists():
        app.mount("/_next", StaticFiles(directory=FRONTEND_DIST / "_next"), name="next")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            candidate = (FRONTEND_DIST / path).resolve()
            if path and FRONTEND_DIST.resolve() in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        async def no_frontend():
            return HTMLResponse("<h1>DISCUTOX API is running</h1><p>The frontend build was not found. "
                                "Run <code>setup.bat</code> (or <code>npm run build</code> in /frontend).</p>"
                                "<p>API docs: <a href='/api/docs'>/api/docs</a></p>")
    return app


app = create_app()
