"""Opt-in sandbox financial alerts. One demo account and one fixed test inbox."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Uuid, select
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.models import Notification
from app.providers.zeptomail import address, render
from app.services.kora_payouts import lifespan as payouts

log = logging.getLogger("uvicorn.error")
KINDS = ("salary_received", "split_pending", "split_completed", "split_incomplete",
         "transfer_completed", "transfer_failed", "transfer_reversed")
jobs = Table("deliveries", MetaData(schema="paysplit_mail"),
             Column("id", Uuid, primary_key=True), Column("state", String),
             Column("attempts", Integer), Column("due", DateTime(timezone=True)))


def config():
    key = os.environ["PAYSPLIT_MAIL_TOKEN"].strip().removeprefix("Zoho-enczapikey ").strip()
    since = datetime.fromisoformat(os.environ["PAYSPLIT_TEST_SINCE"])
    if not key or not key.isascii() or not key.isprintable() or " " in key or not since.tzinfo:
        raise ValueError("Check mail settings")
    return (UUID(os.environ["KORA_DEMO_USER_ID"]), since,
            address(os.environ["PAYSPLIT_SMTP_TEST_TO"]), key)


def deliver(kind, recipient, key):
    subject, _, html = render(kind)
    try:
        response = httpx.post("https://cpaas.zoho.com/v1.1/email",
            headers={"Authorization": "Zoho-enczapikey " + key},
            json={"from": {"address": "paysplit_ng@talentnation.ai", "name": "PaySplit NG"},
                  "to": [{"email_address": {"address": recipient}}],
                  "subject": subject, "htmlbody": html},
            timeout=12, follow_redirects=False)
        if response.status_code == 429:
            return "retry"
        if 400 <= response.status_code < 500:
            log.warning("Sandbox mail rejected HTTP %s", response.status_code)
            return "failed"
        if response.is_success and response.json()["data"][0]["code"] == "EM_104":
            return "accepted"
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return "retry"
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
        pass
    return "review"  # A lost response can mean the provider already accepted it.


def tick(sessions, options, send=deliver):
    uid, since, recipient, token = options
    now = datetime.now(timezone.utc)
    j = jobs.c
    eligible = (j.state == "retry") & (j.due <= now)
    with sessions() as db:
        row = db.execute(select(Notification.id, Notification.kind, j.attempts)
            .outerjoin(jobs, j.id == Notification.id)
            .where(Notification.user_id == uid, Notification.created_at >= since,
                   Notification.kind.in_(KINDS), j.id.is_(None) | eligible)
            .order_by(Notification.created_at, Notification.id).limit(1)).first()
        if not row:
            return
        ident, kind, previous = row
        attempts = (previous or 0) + 1
        claim = dict(state="sending", attempts=attempts, due=now)
        if previous is None:
            try:
                db.execute(jobs.insert().values(id=ident, **claim))
            except IntegrityError:
                db.rollback()
                return
        elif db.execute(jobs.update().where(j.id == ident, eligible,
                                            j.attempts == previous).values(**claim)).rowcount != 1:
            return
        db.commit()
    state = send(kind, recipient, token)
    if state == "retry" and attempts >= 4:
        state = "failed"
    with sessions.begin() as db:
        db.execute(jobs.update().where(j.id == ident).values(
            state=state, due=now + timedelta(seconds=60 * 2**(attempts-1))))
    log.info("Sandbox mail %s %s", kind, state)
    return state


async def watch(options):
    while True:
        try:
            await asyncio.to_thread(tick, SessionLocal, options)
        except Exception:
            log.error("Sandbox mail scan failed. Check the delivery table and database access.")
        await asyncio.sleep(20)


@asynccontextmanager
async def lifespan(app):
    async with payouts(app):
        task = None
        if os.getenv("PAYSPLIT_HOSTED_MAIL") == "enabled":
            try:
                task = asyncio.create_task(watch(config()))
                log.info("Sandbox mail worker started")
            except (KeyError, ValueError):
                log.error("Sandbox mail disabled. Check environment settings.")
        try:
            yield
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
