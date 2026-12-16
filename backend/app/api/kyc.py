"""Nigeria sandbox only. Never trust a client-supplied verification decision."""
from app.models import Notification
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.auth import confirmed_user
from app.api.onboarding import read_state, summary
from app.core.config import settings
from app.core.database import get_db
from app.models import KYCVerification as Check

router = APIRouter(tags=["KYC"])
API = "https://sandbox.dojah.io/api/v1/kyc/verification"


def obj(value):
    return value if isinstance(value, dict) else {}


class VerificationLookup404(HTTPException):
    """Only a 404 from fetching a previously bound reference."""
    def __init__(self):
        super().__init__(502, "Dojah session lookup returned HTTP 404. If still pending after five minutes, select Start fresh verification.")


def provider(*, launch=None, reference=None):
    if not (settings.DOJAH_APP_ID and settings.DOJAH_WIDGET_ID and settings.DOJAH_SECRET_KEY):
        raise HTTPException(503, "Missing Dojah sandbox settings")
    headers = {"AppId": settings.DOJAH_APP_ID, "Authorization": settings.DOJAH_SECRET_KEY}
    try:
        with httpx.Client(headers=headers, timeout=12, follow_redirects=False) as client:
            if launch:
                response = client.post(API + "/initiate", json={
                    "widget_id": settings.DOJAH_WIDGET_ID, "reference_id": launch,
                    "metadata": {"paysplit_attempt": launch}})
            else:
                response = client.get(API, params={"reference_id": reference})
        if not response.is_success:
            if not launch and reference and response.status_code == 404:
                raise VerificationLookup404()
            operation = "session creation" if launch else "session lookup"
            raise HTTPException(502, f"Dojah {operation} returned HTTP {response.status_code}")
        data = obj(response.json())
        if data and not data.get("error"):
            return obj(data.get("entity", data))
    except (httpx.HTTPError, ValueError):
        pass
    raise HTTPException(502, "Dojah sandbox unavailable or invalid response")


def active(db, uid, lock=False):
    profile, check, account = read_state(db, uid, lock=lock)
    if profile.country != "NG" or not summary(profile, check, account)["profile_complete"]:
        raise HTTPException(409, "Complete your Nigerian profile first")
    return profile, check


@router.post("/kyc/start")
def start(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    try:
        with db.begin():
            profile, row = active(db, identity[0], True)
            if row and (row.provider != "dojah" or row.status in ("approved", "in_review")):
                raise HTTPException(409, "Check current verification status")
            if not row or row.status == "rejected":
                row = Check(id=uuid4(), user_id=profile.id, provider="dojah",
                            created_at=datetime.now(timezone.utc),
                            verification_type="identity", status="pending", liveness_verified=False)
                db.add(row)
            attempt = row.id.hex
            old = row.provider_reference
            names = (profile.first_name, profile.last_name)
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "Check existing verification") from None
    # Release database locks before network I/O. Retries reuse this attempt.
    result = provider(launch=attempt)
    code, ref = result.get("ucode"), result.get("reference_id")
    if not (isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,200}", code)
            and isinstance(ref, str) and 0 < len(ref) <= 255 and (not old or old == ref)):
        raise HTTPException(502, "Missing or conflicting Dojah session")
    try:
        with db.begin():
            current, row = active(db, identity[0], True)
            if (names != (current.first_name, current.last_name)
                    or not row or row.id.hex != attempt or row.status != "pending"
                    or row.provider_reference not in (None, ref)):
                raise HTTPException(409, "Session changed")
            row.provider_reference = ref
    except IntegrityError:
        raise HTTPException(409, "Session already bound") from None
    return {"status": "pending", "verification_url": "https://identity.dojah.io/verify/" + code}


def liveness_passed(record):
    selfie = obj(obj(record.get("data")).get("selfie"))
    return (record.get("verification_status") == "Completed"
            and record.get("status") is True
            and record.get("verification_mode") == "LIVENESS"
            and selfie.get("status") is True)


def decision(record, profile, *, explain=False):
    state = record.get("verification_status")
    if state in ("Failed", "Abandoned"):
        return "rejected"
    if state == "Ongoing":
        return "pending"
    data = obj(record.get("data"))
    govt = obj(data.get("government_data"))
    kind = str(record.get("id_type")).lower()
    if (not liveness_passed(record) or kind not in ("nin", "bvn")
            or govt.get("status") is not True):
        return "in_review"
    source = obj(obj(govt.get("data")).get(kind))
    person = obj(source.get("entity", source))
    fields = ("first_name", "last_name")
    if any(not isinstance(person.get(k), str) or not person[k].strip() for k in fields):
        return "in_review"
    if any(person[k].strip().casefold() != getattr(profile, k).strip().casefold() for k in fields):
        return "name_mismatch" if explain else "in_review"
    return "approved"


def sync(db, uid, ref):
    record = provider(reference=ref)
    if (record.get("reference_id") != ref or not record.get("verification_status")
            or record.get("widget_id", settings.DOJAH_WIDGET_ID) != settings.DOJAH_WIDGET_ID):
        raise HTTPException(502, "Unmatched Dojah result")
    with db.begin():
        profile, row = active(db, uid, True)
        if not row or row.provider != "dojah" or row.provider_reference != ref:
            return "superseded"
        if row.status in ("approved", "rejected"):
            return row.status
        if obj(record.get("metadata")).get("paysplit_attempt", row.id.hex) != row.id.hex:
            raise HTTPException(502, "Unmatched verification attempt")
        result = decision(record, profile, explain=True)
        row.status = "in_review" if result == "name_mismatch" else result
        if result == "name_mismatch":
            row.rejection_reason = "name_mismatch"
        elif row.rejection_reason == "name_mismatch":
            row.rejection_reason = None
        if row.status in ("approved", "rejected"):
            db.add(Notification(user_id=uid, event_id=row.id, kind="verification_" + row.status,
                                message=f"Your identity verification was {row.status}."))
        row.liveness_verified = liveness_passed(record)
        if row.status == "approved":
            row.verified_at = datetime.now(timezone.utc)
            row.verification_type = record["id_type"].lower()
        return row.status


@router.get("/kyc/status")
def status(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        profile, check, account = read_state(db, identity[0])
        result = summary(profile, check, account)
        if can_restart(check, account):
            result["review_reason"] = "name_mismatch"
        return result


def can_restart(row, account):
    return (account is None and row is not None and row.provider == "dojah"
            and row.status == "in_review" and row.liveness_verified
            and row.rejection_reason == "name_mismatch"
            and API.startswith("https://sandbox.dojah.io/"))


@router.post("/kyc/restart")
def restart(identity=Depends(confirmed_user), db=Depends(get_db)):
    """Close only the caller's mismatched sandbox attempt. Never reuse its evidence."""
    with db.begin():
        _, row, account = read_state(db, identity[0], lock=True)
        if not can_restart(row, account):
            raise HTTPException(409, "This verification cannot be restarted.")
        row.status = "rejected"
        row.rejection_reason = "name_mismatch_restart_requested"
        row.liveness_verified = False
    return {"status": "rejected"}


@router.post("/kyc/fresh")
def fresh(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    """Replace one stalled sandbox attempt. Do not release the profile lock for edits."""
    response.headers["Cache-Control"] = "no-store"
    uid = identity[0]
    if not API.startswith("https://sandbox.dojah.io/"):
        raise HTTPException(403, "Sandbox only")
    with db.begin():
        _, row = active(db, uid, True)
        if not row or row.provider != "dojah" or row.status != "pending" or not row.provider_reference:
            raise HTTPException(409, "Only a pending verification can be replaced.")
        created = row.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - created).total_seconds() < 300:
            raise HTTPException(409, "Wait five minutes from starting verification before replacing it.")
        old_id, ref = row.id, row.provider_reference

    # Reconcile a delayed completion before creating anything. No lock across network I/O.
    try:
        if sync(db, uid, ref) != "pending":
            return {"status": "updated"}
    except VerificationLookup404:
        # Only an explicit, age-checked sandbox restart may replace an
        # unavailable reference. Never treat a missing result as approval.
        pass
    new_id = uuid4()
    result = provider(launch=new_id.hex)
    code, new_ref = result.get("ucode"), result.get("reference_id")
    if not (isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,200}", code)
            and isinstance(new_ref, str) and 0 < len(new_ref) <= 255 and new_ref != ref):
        raise HTTPException(502, "Dojah did not supply a new session. Your previous attempt is unchanged.")
    try:
        with db.begin():
            _, row = active(db, uid, True)
            if (not row or row.id != old_id or row.status != "pending"
                    or row.provider_reference != ref or row.provider != "dojah"):
                raise HTTPException(409, "Verification changed. Check your status again.")
            row.status = "rejected"
            row.rejection_reason = "superseded_stalled_sandbox_session"
            row.liveness_verified = False
            db.flush()
            db.add(Check(id=new_id, user_id=uid, provider="dojah", provider_reference=new_ref,
                         created_at=datetime.now(timezone.utc), verification_type="identity",
                         status="pending", liveness_verified=False))
    except IntegrityError:
        raise HTTPException(409, "Session already bound. Check your status again.") from None
    return {"status": "pending", "verification_url": "https://identity.dojah.io/verify/" + code}


@router.post("/kyc/refresh")
def refresh(identity=Depends(confirmed_user), db=Depends(get_db)):
    with db.begin():
        _, row = active(db, identity[0])
        if not row or row.provider != "dojah" or not row.provider_reference:
            raise HTTPException(409, "Start verification first")
        if row.status in ("approved", "rejected"):
            return {"status": row.status}
        ref = row.provider_reference
    return {"status": sync(db, identity[0], ref)}


def receive(db, ref):
    with db.begin():
        row = db.scalar(select(Check).where(Check.provider == "dojah", Check.provider_reference == ref))
        if not row or row.status in ("approved", "rejected"):
            return
        uid = row.user_id
    sync(db, uid, ref)


@router.post("/webhooks/dojah")
async def webhook(request: Request, db=Depends(get_db)):
    secret = settings.DOJAH_WEBHOOK_SECRET
    if not secret:
        raise HTTPException(503, "Configure Dojah webhook secret")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 1048576:
            raise HTTPException(413, "Event too large")
        raw.extend(chunk)
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    signature = request.headers.get("x-dojah-signature", "")
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(401, "Invalid signature")
    try:
        ref = obj(json.loads(raw)).get("reference_id")
    except ValueError:
        raise HTTPException(400, "Invalid event") from None
    if isinstance(ref, str) and 0 < len(ref) <= 255:
        await run_in_threadpool(receive, db, ref)
    return {"received": True}
