"""HePaid Test webhook adapter. Amounts are integer kobo."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import time


class InvalidSignature(ValueError):
    pass


@dataclass(frozen=True)
class Deposit:
    reference: str
    account_id: str
    gross: int
    fee: int


def parse_delivery(raw, header, secret, *, now=None):
    match = re.fullmatch(r"t=([0-9]{1,12}),v1=([0-9a-f]{64})", header)
    if not match:
        raise InvalidSignature()
    timestamp, signature = match.groups()
    if abs((time.time() if now is None else now) - int(timestamp)) > 300:
        raise InvalidSignature()
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + raw, hashlib.sha256)
    if not hmac.compare_digest(expected.hexdigest(), signature):
        raise InvalidSignature()
    event = json.loads(raw)
    if not isinstance(event, dict) or event.get("mode") != "Test":
        raise ValueError("Expected a test event")
    if not isinstance(event.get("type"), str) or not event.get("id"):
        raise ValueError("Invalid event")
    if event["type"] != "virtual_account.credited":
        return None
    data = event["data"]
    tx, account = data["transaction"], data["virtualAccount"]
    if (tx["mode"], account["mode"], tx["status"], tx["source"], tx["currency"],
            account["currency"]) != ("Test", "Test", "Succeeded", "VirtualAccount", "NGN", "NGN"):
        raise ValueError("Unsupported credit")
    if not isinstance(account["id"], str) or not account["id"] or tx["virtualAccountId"] != account["id"]:
        raise ValueError("Account mismatch")
    gross, fee = tx["amount"], tx["fee"]
    if type(gross) is not int or type(fee) is not int or not 0 <= fee < gross <= 2**63-1:
        raise ValueError("Invalid credit amount")
    if not isinstance(tx["reference"], str) or not tx["reference"].strip():
        raise ValueError("Missing transaction reference")
    return Deposit(tx["reference"], account["id"], gross, fee)
