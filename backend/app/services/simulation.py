"""Order status simulator.

Advances orders through the lifecycle on configurable intervals::

    placed -> accepted -> preparing -> out_for_delivery -> delivered

Each tick advances an order by at most one valid step (enforced by
``set_order_status``), so no invalid transition can occur. Cancelled and
delivered orders are terminal and stop progressing. Stage timestamps are
persisted in PostgreSQL.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import TERMINAL_STATUSES, Order
from app.services.orders import set_order_status

logger = logging.getLogger(__name__)

# status -> (next status, cumulative seconds from placement at which it starts)
def _stage_thresholds() -> dict[str, tuple[str, int]]:
    return {
        "placed": ("accepted", settings.order_stage_accept_seconds),
        "accepted": ("preparing", settings.order_stage_prepare_seconds),
        "preparing": ("out_for_delivery", settings.order_stage_out_for_delivery_seconds),
        "out_for_delivery": ("delivered", settings.order_stage_deliver_seconds),
    }


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def compute_target_status(order: Order, elapsed_seconds: float) -> str | None:
    """Return the next status for ``order`` given ``elapsed_seconds``, or ``None``."""
    mapping = _stage_thresholds()
    if order.status in TERMINAL_STATUSES or order.status not in mapping:
        return None
    next_status, threshold = mapping[order.status]
    if elapsed_seconds >= threshold:
        return next_status
    return None


def advance_due_orders(db: Session, *, now: datetime | None = None) -> int:
    """Advance every eligible order by one step. Returns the number advanced."""
    now = now or datetime.now(timezone.utc)
    active = list(
        db.scalars(
            select(Order).where(Order.status.notin_(TERMINAL_STATUSES)).order_by(Order.id)
        ).unique()
    )
    advanced = 0
    for order in active:
        elapsed = (now - _as_utc(order.placed_at)).total_seconds()
        target = compute_target_status(order, elapsed)
        if target is not None:
            set_order_status(order, target, now)
            db.add(order)
            advanced += 1
    if advanced:
        db.commit()
    return advanced


async def run_simulation_loop(stop_event: asyncio.Event | None = None) -> None:
    """Background loop advancing orders on the configured tick interval."""
    if not settings.order_simulation_enabled:
        logger.info("Order status simulation is disabled")
        return
    interval = max(settings.order_simulation_tick_seconds, 1)
    logger.info("Order status simulation started (tick=%ss)", interval)
    while stop_event is None or not stop_event.is_set():
        try:
            with SessionLocal() as db:
                advanced = advance_due_orders(db)
                if advanced:
                    logger.debug("Advanced %s order(s)", advanced)
        except Exception:  # noqa: BLE001 - never let the loop die
            logger.exception("Order simulation tick failed")
        try:
            await asyncio.sleep(interval)
        except asyncio.CancelledError:  # pragma: no cover - shutdown path
            break
