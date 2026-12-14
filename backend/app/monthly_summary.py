"""Read-only monthly totals and an explicit, single-profile sandbox publisher."""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, UUID, uuid5

from dotenv import load_dotenv
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models import (Notification, Profile, SalaryAccount, SalaryPayment,
                        SplitAllocation, SplitExecution)

WAT = timezone(timedelta(hours=1))


def previous_month(now):
    return (now.astimezone(WAT).replace(day=1) - timedelta(days=1)).strftime("%Y-%m")


def report(db, uid, month):
    start = datetime.strptime(month, "%Y-%m").replace(tzinfo=WAT)
    end = (start + timedelta(days=32)).replace(day=1)
    start, end = (d.astimezone(timezone.utc) for d in (start, end))
    p, e, a = SalaryPayment, SplitExecution, SplitAllocation
    accounts = select(SalaryAccount.id).where(SalaryAccount.user_id == uid)
    salary = db.scalar(select(func.sum(p.amount_kobo)).where(
        p.salary_account_id.in_(accounts), p.recorded_at >= start, p.recorded_at < end))
    runs = select(e.id).join(p, p.id == e.payment_id).where(
        p.salary_account_id.in_(accounts), e.created_at >= start, e.created_at < end)
    result = dict(month=month, timezone="Africa/Lagos", currency="NGN",
                  salary_received_kobo=int(salary or 0),
                  split_count=db.scalar(select(func.count()).select_from(runs.subquery())),
                  wallet_credits_kobo=0, beneficiary_paid_kobo=0, pending_kobo=0,
                  failed_kobo=0, reversed_kobo=0, skipped_count=0, review_count=0)
    for status, dest, amount in db.execute(select(a.status, a.destination, a.allocated_kobo)
                                           .where(a.execution_id.in_(runs))):
        if status == "completed" and dest.startswith("wallet:"):
            result["wallet_credits_kobo"] += amount
        elif status == "completed" and dest.startswith("beneficiary:"):
            result["beneficiary_paid_kobo"] += amount
        elif status in ("pending", "retrying"):
            result["pending_kobo"] += amount
        elif status in ("failed", "reversed"):
            result[status + "_kobo"] += amount
        elif status.startswith("skipped_"):
            result["skipped_count"] += 1
        else:
            result["review_count"] += 1
    return result


def publish(db, uid, now):
    month = previous_month(now)
    if not db.scalar(select(Profile.is_active).where(Profile.id == uid).with_for_update()):
        raise ValueError("Active test profile required")
    event = uuid5(NAMESPACE_URL, f"paysplit:monthly:{uid}:{month}")
    if db.scalar(select(Notification.id).where(Notification.user_id == uid,
                 Notification.event_id == event, Notification.kind == "monthly_summary")):
        return "Already recorded"
    data = report(db, uid, month)
    if not data["salary_received_kobo"] and not data["split_count"]:
        return "No activity. No notification created."
    message = (f"{month} summary: {data['split_count']} salary split(s). "
               "Open your monthly report for current transfer statuses and totals.")
    db.add(Notification(user_id=uid, event_id=event, kind="monthly_summary", message=message))
    db.flush()
    return "Monthly notification recorded"


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--preview", action="store_true")
    modes.add_argument("--apply", action="store_true")
    parser.add_argument("--month", help="Preview only, YYYY-MM")
    args = parser.parse_args()
    if args.apply and args.month:
        parser.error("Publishing is limited to the previous month")
    load_dotenv()
    uid = UUID(os.environ["PAYSPLIT_TEST_USER_ID"])
    now = datetime.now(WAT)
    with SessionLocal.begin() as db:
        if args.apply:
            output = publish(db, uid, now)
        else:
            month = args.month or previous_month(now)
            if not db.scalar(select(Profile.is_active).where(Profile.id == uid)):
                parser.error("Active test profile required")
            output = json.dumps(report(db, uid, month), indent=2)
    print(output)


if __name__ == "__main__":
    main()
