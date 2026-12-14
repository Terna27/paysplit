"""One daily in-app reminder check for the configured sandbox profile."""
import argparse
import os
from datetime import date, datetime, timedelta
from uuid import UUID, uuid5, NAMESPACE_URL

from dotenv import load_dotenv
from sqlalchemy import select

from app.api.dashboard import next_date, WAT
from app.core.database import SessionLocal
from app.models import Notification, Profile
from app.models.notification import ReminderPreference


def schedule(day, days_before, today):
    due = next_date(day, today)
    if not due or not days_before or not 1 <= days_before <= 7:
        return None
    if due - timedelta(days=days_before) < today:
        due = next_date(day, due + timedelta(days=1))
    return due, due - timedelta(days=days_before)


def check(db, uid, today, apply=False):
    query = select(Profile).where(Profile.id == uid, Profile.is_active)
    profile = db.scalar(query.with_for_update() if apply else query)
    if not profile:
        return "No active test profile"
    pref = db.get(ReminderPreference, uid)
    dates = schedule(profile.expected_salary_day, pref.days_before if pref else None, today)
    if not dates:
        return "Reminder disabled or payday unset"
    due, reminder = dates
    if not apply or reminder != today:
        return f"Expected payday {due}. Reminder date {reminder}. No changes."
    key = uuid5(NAMESPACE_URL, f"paysplit:payday:{uid}:{due}")
    if db.scalar(select(Notification.id).where(Notification.user_id == uid,
                 Notification.kind == "payday_reminder", Notification.event_id == key)):
        return "Already recorded"
    db.add(Notification(user_id=uid, kind="payday_reminder", event_id=key,
                        message=f"Your next expected payday is {due}. Check your split rules."))
    db.flush()
    return "In-app reminder created"


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.demo:
        due, reminder = schedule(25, 1, date(2026, 12, 14))
        print(f"Example payday {due}. Reminder date {reminder}. No database changes.")
        return
    load_dotenv()
    uid = UUID(os.environ["PAYSPLIT_TEST_USER_ID"])
    with SessionLocal.begin() as db:
        result = check(db, uid, datetime.now(WAT).date(), args.apply)
    print(result)


if __name__ == "__main__":
    main()
