"""HePaid test-only virtual account adapter."""
import logging
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings

BASE = "https://hepaid-be-dev-14573850302.europe-west1.run.app/v1"


class GatewayError(Exception):
    pass


def client():
    if settings.HEPAID_BASE_URL.rstrip("/") != BASE or not settings.HEPAID_SECRET_KEY.startswith("hp_test_sk_"):
        raise GatewayError("Check HEPAID_BASE_URL and HEPAID_SECRET_KEY")
    return httpx.Client(base_url=BASE + "/", timeout=12, follow_redirects=False,
                        headers={"Authorization": "Bearer " + settings.HEPAID_SECRET_KEY})


def request(api, method, path, **kwargs):
    try:
        response = api.request(method, path, **kwargs)
        body = response.json()
    except (httpx.HTTPError, ValueError):
        raise GatewayError("Provider unavailable or unreadable response") from None
    if not isinstance(body, dict):
        raise GatewayError("Invalid response")
    error = body.get("error") or {}
    code = error.get("code") if isinstance(error, dict) else None
    if method == "GET" and response.status_code == 404 and code == "not_found":
        return None
    if not response.is_success or body.get("success") is not True or not isinstance(body.get("data"), dict):
        raise GatewayError(f"HePaid HTTP {response.status_code}")
    return body["data"]


def verify_product(api):
    data = request(api, "GET", "product")
    if not data or data.get("mode") != "Test" or data.get("keyKind") != "Secret":
        raise GatewayError("Expected a HePaid Test secret key")


def check():
    with client() as api:
        verify_product(api)


@asynccontextmanager
async def lifespan(app):
    log = logging.getLogger("uvicorn.error")
    try:
        await run_in_threadpool(check)
    except GatewayError as exc:
        log.warning("HePaid sandbox check failed: %s", exc)
    else:
        log.info("HePaid sandbox verified: Test mode")
    yield


def reserve(api, owner: UUID, identity_type, number):
    if identity_type not in ("Bvn", "Nin") or len(number) != 11 or not number.isascii() or not number.isdigit():
        raise ValueError("Use a provider-approved 11-digit sandbox identity")
    verify_product(api)
    reference = "ps_" + owner.hex
    account = request(api, "GET", "virtual-accounts/" + reference)
    if account is None:
        customer = {"name": "PaySplit Demo", "email": reference + "@example.com",
                    "externalId": str(owner)}
        account = request(api, "POST", "virtual-accounts",
                          headers={"Idempotency-Key": "reserve-" + reference},
                          json={"reference": reference, "currency": "NGN", "customer": customer,
                                "identity": {"type": identity_type, "number": number}})
    customer = account.get("customer")
    if (account.get("reference") != reference or account.get("mode") != "Test"
            or account.get("currency") != "NGN" or not isinstance(customer, dict)
            or customer.get("externalId") != str(owner) or not account.get("id")):
        raise GatewayError("Account identity mismatch")
    if account.get("status") == "Pending":
        return {"provider_reference": account["id"], "status": "pending"}
    if account.get("status") != "Active":
        raise GatewayError("Account needs provider review")
    for bank in account.get("accounts") or []:
        if isinstance(bank, dict) and bank.get("accountNumber") and bank.get("bankName"):
            return {"provider_reference": account["id"], "status": "active",
                    "account_number": bank["accountNumber"], "bank_name": bank["bankName"],
                    "account_name": bank.get("accountName") or account.get("accountName"),
                    "bank_code": bank.get("bankCode")}
    raise GatewayError("Missing bank details")


if __name__ == "__main__":
    try:
        check()
    except GatewayError as exc:
        raise SystemExit(str(exc)) from None
    print("HePaid sandbox verified: Test mode")
