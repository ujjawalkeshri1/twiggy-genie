from contextlib import asynccontextmanager
import asyncio
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount

from app.api_auth import router as auth_router
from app.api_commerce import router as commerce_router
from app.api_chat import router as chat_router
from app.config import settings
from app.database import engine
from app.database import Base
from app.seed import seed_database
from app.mcp_server import mcp
from app.security import decode_access_token

mcp_http_app = mcp.streamable_http_app()


class McpBearerMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/mcp"):
            authorization = request.headers.get("authorization", "")
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not token:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Bearer authentication required"},
                )
            try:
                request.state.user_id = decode_access_token(token)
            except ValueError as exc:
                return JSONResponse(status_code=401, content={"detail": str(exc)})
        return await call_next(request)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    dataset_dir = settings.project_root if hasattr(settings, "project_root") else Path(__file__).resolve().parents[2] / "dataset"
    seed_database(dataset_dir)
    async def lifecycle_simulator():
        from datetime import datetime, timedelta
        from sqlalchemy import select
        from app.database import SessionLocal
        from app.models import Order, OrderTransition
        while True:
            await asyncio.sleep(30)
            db = SessionLocal()
            try:
                now = datetime.utcnow()
                transitions = [
                    ("PLACED", "ACCEPTED"),
                    ("ACCEPTED", "PREPARING"),
                    ("PREPARING", "OUT_FOR_DELIVERY"),
                    ("OUT_FOR_DELIVERY", "DELIVERED"),
                ]
                for from_status, to_status in transitions:
                    rows = db.scalars(
                        select(Order).where(
                            Order.status == from_status,
                            Order.updated_at <= now - timedelta(seconds=30),
                        )
                    ).all()
                    for order in rows:
                        order.status = to_status
                        db.add(OrderTransition(order_id=order.id, status=to_status))
                db.commit()
            finally:
                db.close()
    simulator_task = asyncio.create_task(lifecycle_simulator())
    async with mcp_http_app.router.lifespan_context(mcp_http_app):
        try:
            yield
        finally:
            simulator_task.cancel()


app = FastAPI(
    title="Twiggy Genie",
    version="1.0.0",
    description="Twiggy Commerce API and MCP-backed food ordering assistant",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[item.strip() for item in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(McpBearerMiddleware)
app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(chat_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "twiggy-genie"}


app.mount("/", app=mcp_http_app)
