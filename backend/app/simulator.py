"""Background order-status simulator: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
import asyncio
import logging

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import Order
from app.services import LIFECYCLE, advance_order

log = logging.getLogger("twiggy.simulator")


def tick() -> int:
    db = SessionLocal()
    try:
        rows = db.scalars(select(Order).where(Order.status.in_(LIFECYCLE[:-1]))).all()
        return sum(1 for order in rows if advance_order(db, order))
    finally:
        db.close()


async def run_forever() -> None:
    interval = max(1, min(10, settings.simulator_step_seconds))
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(tick)
        except Exception:  # keep the loop alive; the next tick retries
            log.exception("order simulator tick failed")
