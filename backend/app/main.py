import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app import simulator
from app.api_auth import router as auth_router
from app.api_chat import router as chat_router
from app.api_commerce import router as commerce_router
from app.config import find_dataset_dir, llm_config, settings
from app.database import Base, engine
from app.mcp_server import mcp
from app.security import decode_access_token
from app.seed import seed_database

log = logging.getLogger("twiggy")
mcp_http_app = mcp.streamable_http_app()


class McpBearerMiddleware:
    """Per-user bearer authentication for the MCP endpoint (pure ASGI so streaming is untouched)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp" and scope["method"] != "OPTIONS":
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            scheme, _, token = headers.get("authorization", "").partition(" ")
            error = None
            if scheme.lower() != "bearer" or not token:
                error = "Bearer authentication required"
            else:
                try:
                    scope.setdefault("state", {})["user_id"] = decode_access_token(token.strip())
                except ValueError as exc:
                    error = str(exc)
            if error:
                response = JSONResponse(
                    status_code=401,
                    content={"detail": error},
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.sqlalchemy_url.startswith("sqlite") and (
        settings.uses_default_secret or len(settings.jwt_secret.encode("utf-8")) < 32
    ):
        raise RuntimeError("Set JWT_SECRET to a random value of at least 32 bytes before running against PostgreSQL.")
    Base.metadata.create_all(engine)
    seed_database(find_dataset_dir())
    if settings.uses_default_secret:
        log.warning("JWT_SECRET is the development default. Set a strong JWT_SECRET in production.")
    simulator_task = asyncio.create_task(simulator.run_forever())
    async with mcp_http_app.router.lifespan_context(mcp_http_app):
        try:
            yield
        finally:
            simulator_task.cancel()


app = FastAPI(
    title="Twiggy Genie",
    version="2.0.0",
    description="Twiggy Commerce API, MCP server (/mcp) and the Genie food-ordering agent",
    lifespan=lifespan,
)
app.add_middleware(McpBearerMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=False,  # auth is a bearer token in the Authorization header, not cookies
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)
app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(chat_router)


@app.get("/health")
def health():
    llm = llm_config(settings)
    return {
        "status": "ok",
        "service": "twiggy-genie",
        "version": app.version,
        "source_commit": os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("SOURCE_COMMIT"),
        "agent_mode": "llm" if llm else "deterministic",
        "llm_provider": llm["provider"] if llm else None,
        "llm_model": llm["model"] if llm else None,
    }


app.mount("/", app=mcp_http_app)
