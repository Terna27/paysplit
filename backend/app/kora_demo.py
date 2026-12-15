"""Local sandbox tooling. Never credits the PaySplit ledger from a simulation response."""
import argparse
import httpx
from fastapi import HTTPException
from app.api import kora
from app.core.config import settings
from app.core.database import SessionLocal


def main():
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--check", action="store_true")
    options.add_argument("--simulate", type=int, metavar="NAIRA")
    options.add_argument("--reconcile", metavar="CHARGE_REFERENCE")
    args = parser.parse_args()
    uid = kora.binding()
    with SessionLocal() as db:
        if args.reconcile:
            print(kora.reconcile(db, args.reconcile))
            return
        ref = settings.KORA_ACCOUNT_REFERENCE
        account = kora.fetch("virtual-bank-account/" + ref)
        number = account.get("account_number")
        if (account.get("account_reference") != ref or account.get("currency") != "NGN"
                or account.get("account_status") != "active"
                or not isinstance(number, str) or not number.isdigit() or len(number) != 10):
            raise SystemExit("Check Kora sandbox account binding")
        value = 500000 if args.check else args.simulate
        plan = kora.wallet_review(db, uid, kora.kobo(value), kora=True)
        print("Kora account ending:", number[-4:], "Demo user:", uid)
        print("Preview NGN:", value, "Remaining NGN:", plan["remaining"]/100)
        if args.check:
            return
    if input("Type SIMULATE to submit ONE sandbox deposit: ") != "SIMULATE":
        return
    try:
        response = httpx.post(kora.BASE + "virtual-bank-account/sandbox/credit",
            headers={"Authorization": "Bearer " + settings.KORA_SECRET_KEY},
            json={"account_number": number, "currency": "NGN", "amount": value}, timeout=30)
        if response.is_success and response.json().get("status") is True:
            print("Simulation accepted. Verify webhook and ledger before repeating.")
            return
        print("HTTP", response.status_code)
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    raise SystemExit("Check Kora Pay-ins before retrying. Result uncertain.")


if __name__ == "__main__":
    try:
        main()
    except HTTPException as exc:
        raise SystemExit(exc.detail) from None
