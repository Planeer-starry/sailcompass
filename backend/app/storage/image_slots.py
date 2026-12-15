"""Short database locks for quota admission. No transaction spans a model call."""
import time
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import text, update
from sqlmodel import select

from .models import ImageReservation, PlanMembership, User

active_slot: ContextVar[str | None] = ContextVar("image_slot", default=None)


@contextmanager
def slot_context(key):
    token = active_slot.set(key)
    try:
        yield
    finally:
        active_slot.reset(token)


def locked_plan(session, owner_id):
    from ..domain.plan_limits import membership_tier
    if session.get_bind().dialect.name == "sqlite":
        session.execute(text("BEGIN IMMEDIATE"))
    else:
        session.exec(select(User).where(User.id == owner_id).with_for_update()).one()
    row = session.exec(select(PlanMembership).where(PlanMembership.user_id == owner_id)).first()
    now = time.time()
    return membership_tier(row.model_dump() if row else {}, now), now


def consume_memory_slot(slots, owner_id):
    slot = slots.get(active_slot.get())
    if not slot or slot.owner_id != owner_id or slot.remaining <= 0 or slot.expires_at <= time.time():
        raise RuntimeError("生图预留额度已失效")
    slot.remaining -= 1


def consume_sql_slot(session, owner_id):
    if session.get_bind().dialect.name != "sqlite":
        session.exec(select(User).where(User.id == owner_id).with_for_update()).one()
    changed = session.execute(update(ImageReservation).where(
        ImageReservation.id == active_slot.get(), ImageReservation.owner_id == owner_id,
        ImageReservation.remaining > 0, ImageReservation.expires_at > time.time(),
    ).values(remaining=ImageReservation.remaining - 1))
    if changed.rowcount != 1:
        raise RuntimeError("生图预留额度已失效")
