"""Single-host sandbox worker. Only reads notifications for one test profile."""
import argparse
import os
import smtplib
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv

from app.providers.zeptomail import TEMPLATES, address, send_test


def open_queue(path, uid, recipient, since):
    db = sqlite3.connect(path, timeout=10)
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS binding (id INTEGER PRIMARY KEY, uid, recipient, since)")
        db.execute("INSERT OR IGNORE INTO binding VALUES (1,?,?,?)", (uid, recipient, since))
        if db.execute("SELECT uid,recipient,since FROM binding WHERE id=1").fetchone() != (uid, recipient, since):
            raise ValueError("Queue already bound to different test settings")
        db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, state TEXT NOT NULL,
            attempts INTEGER DEFAULT 0, due REAL DEFAULT 0)""")
    return db


def enqueue(db, events):
    with db:
        db.executemany("INSERT OR IGNORE INTO jobs(id,kind,state) VALUES (?,?,'queued')",
                       ((str(key), kind) for key, kind in events if kind in TEMPLATES))


def process_one(db, send, now):
    # Commit the claim before SMTP. A crash leaves an ambiguous delivery for manual review.
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT id,kind,attempts FROM jobs
            WHERE state='queued' AND due<=? ORDER BY due,rowid LIMIT 1""", (now,)).fetchone()
        if not row:
            return None
        key, kind, attempts = row
        db.execute("UPDATE jobs SET state='sending', attempts=attempts+1 WHERE id=?", (key,))
    state = "accepted"
    try:
        send(kind)
    except smtplib.SMTPRecipientsRefused as exc:
        codes = [v[0] for v in exc.recipients.values()]
        state = "retry" if codes and all(400 <= c < 500 for c in codes) else "failed"
    except smtplib.SMTPResponseException as exc:
        state = "retry" if 400 <= exc.smtp_code < 500 else "failed"
    except ConnectionRefusedError:
        state = "retry"
    except (KeyError, ValueError, RuntimeError):
        state = "failed"
    except OSError:
        # A lost reply after DATA can mean delivery succeeded. Never blindly resend.
        state = "review"
    if state == "retry":
        state = "queued" if attempts < 3 else "failed"
    with db:
        db.execute("UPDATE jobs SET state=?,due=? WHERE id=?",
                   (state, now + 60 * 2**attempts, key))
    return state


def notifications(uid, since):
    from sqlalchemy import select
    from app.core.database import SessionLocal
    from app.models import Notification
    with SessionLocal() as session:
        return session.execute(select(Notification.id, Notification.kind).where(
            Notification.user_id == uid, Notification.created_at >= since
        ).order_by(Notification.created_at, Notification.id)).all()


def demo():
    db = open_queue(":memory:", "demo", "demo", "demo")
    events = [("1", "welcome"), ("2", "salary_received")]
    enqueue(db, events + events)
    calls = []
    def fake(kind):
        calls.append(kind)
        if len(calls) == 1:
            raise smtplib.SMTPDataError(451, b"temporary")
    results = [process_one(db, fake, t) for t in (0, 1, 60, 120)]
    if results != ["queued", "accepted", "accepted", None]:
        raise RuntimeError("Demo failed")
    print("Demo passed. 2 simulated emails, 1 retry, 2 duplicates skipped. No emails sent.")
    db.close()


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--demo", action="store_true")
    modes.add_argument("--status", action="store_true")
    modes.add_argument("--send-test", action="store_true")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if args.demo:
        return demo()
    load_dotenv()
    uid = UUID(os.environ["PAYSPLIT_TEST_USER_ID"])
    recipient = address(os.environ["PAYSPLIT_SMTP_TEST_TO"])
    since = datetime.fromisoformat(os.environ["PAYSPLIT_TEST_SINCE"])
    if since.tzinfo is None:
        parser.error("Supply a timezone-aware ISO timestamp")
    if args.send_test:
        sender = address(os.environ["PAYSPLIT_SMTP_FROM"])
        if (os.getenv("PAYSPLIT_SMTP_TEST") != "enabled" or not sender.endswith("@talentnation.ai")
                or not os.getenv("PAYSPLIT_SMTP_PASSWORD")
                or os.getenv("PAYSPLIT_SMTP_PORT", "587") not in ("465", "587")):
            parser.error("Check test SMTP settings")
    directory = Path.home() / ".local/state/paysplit"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = open_queue(directory / "test-mail.sqlite3", str(uid), recipient,
                    since.astimezone(timezone.utc).isoformat())
    try:
        while True:
            enqueue(db, notifications(uid, since))
            if args.send_test:
                process_one(db, send_test, time.time())
            print(dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state")), flush=True)
            if not args.watch:
                break
            time.sleep(30)
    finally:
        db.close()


if __name__ == "__main__":
    main()
