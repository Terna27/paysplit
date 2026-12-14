"""Read-only NGN sandbox activity. Salary amounts are net of provider fees."""
import csv
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO, StringIO
from textwrap import wrap
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import String, case, func, literal, select, union_all
from sqlalchemy.orm import aliased

from app.api.dashboard import WAT
from app.api.wallets import owner
from app.core.database import get_db
from app.models import (HePaidReceipt, LedgerAccount, LedgerEntry, SalaryAccount,
                        SalaryPayment, SplitAllocation, SplitExecution)

router = APIRouter(prefix="/transactions", tags=["Transactions"])
Kind = Literal["salary", "wallet", "beneficiary", "wallet_return", "transfer_refund"]


def records(uid):
    p, s, h = SalaryPayment, SalaryAccount, HePaidReceipt
    a, e, l = SplitAllocation, SplitExecution, LedgerEntry
    salary = (select(p.id.label("id"), literal("salary").label("kind"),
              p.recorded_at.label("recorded_at"), p.amount_kobo.label("amount_kobo"),
              literal("confirmed").label("status"), literal("Salary received").label("description"),
              literal("External deposit").label("source"), literal("Salary account").label("destination"),
              p.payment_reference.label("provider_reference"), h.gross_kobo.label("gross_kobo"),
              h.fee_kobo.label("fee_kobo"), e.id.label("execution_id"),
              p.ledger_entry_id.label("ledger_entry_id"))
              .select_from(p).join(s, s.id == p.salary_account_id)
              .outerjoin(h, h.payment_id == p.id).outerjoin(e, e.payment_id == p.id)
              .where(s.user_id == uid))
    allocations = (select(a.id, case((a.destination.startswith("wallet:"), "wallet"),
                          else_="beneficiary"), e.created_at, a.allocated_kobo, a.status,
                          a.rule_name, literal("Salary account"), a.destination,
                          None, None, None, e.id, a.ledger_entry_id)
                   .select_from(a).join(e, e.id == a.execution_id).join(p, p.id == e.payment_id)
                   .join(s, s.id == p.salary_account_id)
                   .where(s.user_id == uid, a.allocated_kobo > 0))
    debit, credit = aliased(LedgerAccount), aliased(LedgerAccount)
    returns = (select(l.id, literal("wallet_return"), l.created_at, l.amount_kobo,
                      literal("completed"), literal("Wallet return"), literal("wallet:") +
                      func.replace(debit.wallet_id.cast(String), "-", ""),
                      literal("Salary account"), None, None, None, None, l.id)
               .select_from(l).join(debit, l.debit_id == debit.id).join(credit, l.credit_id == credit.id)
               .where(l.user_id == uid, debit.user_id == uid, credit.user_id == uid,
                      debit.kind == "wallet", credit.kind == "salary"))
    refunds = (select(l.id, literal("transfer_refund"), l.created_at, l.amount_kobo,
                      literal("completed"), literal("Transfer refund"), literal("Beneficiary transfer"),
                      literal("Salary account"), None, None, None, None, l.id)
               .select_from(l).join(debit, l.debit_id == debit.id).join(credit, l.credit_id == credit.id)
               .where(l.user_id == uid, debit.user_id == uid, credit.user_id == uid,
                      debit.kind.in_(["pending", "clearing"]), credit.kind == "salary",
                      l.reference.startswith("payout:")))
    return union_all(salary, allocations, returns, refunds).subquery()


def midnight(day):
    return datetime.combine(day, time.min, WAT).astimezone(timezone.utc)


def activity(uid, start, end):
    if start and end and start > end:
        raise HTTPException(422, "Start date must be on or before end date")
    t = records(uid)
    q = select(t).order_by(t.c.recorded_at.desc(), t.c.id.desc())
    if start and start != date.min:
        q = q.where(t.c.recorded_at >= midnight(start))
    if end and end != date.max:
        q = q.where(t.c.recorded_at < midnight(end + timedelta(days=1)))
    return t, q


def item(row):
    data = dict(row)
    stamp = data["recorded_at"]
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    data["recorded_at"] = stamp.astimezone(WAT).isoformat()
    if data["kind"] == "wallet_return":
        data["source"] = "wallet:" + str(UUID(data["source"][7:]))
    data.update(reference=str(data["id"]), currency="NGN",
                receipt_available=data["status"] in ("confirmed", "completed"))
    if data["status"] == "failed":
        data["next_step"] = "Check the transfer with support before retrying."
    return data


@router.get("")
def listing(kind: Kind | None = None, status: str | None = None,
            wallet_id: UUID | None = None, beneficiary_id: UUID | None = None,
            start: date | None = None, end: date | None = None,
            search: str = Query("", max_length=180), offset: int = Query(0, ge=0),
            limit: int = Query(25, ge=1, le=100), uid=Depends(owner), db=Depends(get_db)):
    """Newest first. Dates are inclusive in Lagos time. References are transaction IDs."""
    t, q = activity(uid, start, end)
    c = t.c
    if kind:
        q = q.where(c.kind == kind)
    if status:
        q = q.where(c.status == status)
    if wallet_id:
        q = q.where((c.destination == f"wallet:{wallet_id}") | (c.source == f"wallet:{wallet_id.hex}"))
    if beneficiary_id:
        q = q.where(c.destination == f"beneficiary:{beneficiary_id}")
    term = search.strip().lower()
    if term:
        match = (func.lower(c.description).contains(term, autoescape=True) |
                 func.lower(c.provider_reference).contains(term, autoescape=True))
        try:
            match = match | (c.id == UUID(term))
        except ValueError:
            pass
        q = q.where(match)
    return [item(r) for r in db.execute(q.offset(offset).limit(limit)).mappings()]


def download(content, media, name):
    return Response(content, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{name}"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/statement", response_class=Response,
            responses={200: {"content": {"text/csv": {}}}})
def statement(start: date, end: date, uid=Depends(owner), db=Depends(get_db)):
    """Inclusive Lagos dates. Totals by kind and status, in kobo. Fees already deducted."""
    _, q = activity(uid, start, end)
    fields = ("row_type", "reference", "recorded_at", "kind", "status", "description",
              "source", "destination", "currency", "amount_kobo", "gross_kobo",
              "fee_kobo", "provider_reference")
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    totals = defaultdict(lambda: [0, 0])
    for row in db.execute(q).mappings():
        d = item(row)
        d["row_type"] = "transaction"
        writer.writerow({key: safe(d[key]) for key in fields})
        total = totals[d["kind"], d["status"]]
        total[0] += d["amount_kobo"]
        total[1] += d["fee_kobo"] or 0
    for (kind, state), (amount, fees) in sorted(totals.items()):
        writer.writerow(dict(row_type="subtotal", kind=kind, status=state,
                             amount_kobo=amount, fee_kobo=fees, currency="NGN"))
    return download(output.getvalue(), "text/csv", f"paysplit-{start}-{end}.csv")


def statement_data(db, uid, start, end):
    """One database snapshot for both activity and salary ledger balances."""
    _, query = activity(uid, start, end)
    entry, account = LedgerEntry, LedgerAccount
    credit = entry.credit_id == account.id
    debit = entry.debit_id == account.id
    before = entry.created_at < midnight(start) if start != date.min else False
    signed = case((credit, entry.amount_kobo), else_=-entry.amount_kobo)
    sums = (select(func.sum(case((before, signed), else_=0)).label("opening"),
                   func.sum(signed).label("closing"),
                   func.sum(case((before, 0), (credit, entry.amount_kobo), else_=0)).label("credits"),
                   func.sum(case((before, 0), (debit, entry.amount_kobo), else_=0)).label("debits"))
            .select_from(entry).join(account, credit | debit)
            .where(entry.user_id == uid, account.user_id == uid, account.kind == "salary"))
    if end != date.max:
        sums = sums.where(entry.created_at < midnight(end + timedelta(days=1)))
    totals = sums.subquery()
    rows = query.order_by(None).subquery()
    stmt = (select(totals, rows).select_from(totals.outerjoin(rows, literal(True)))
            .order_by(rows.c.recorded_at, rows.c.id))
    result = db.execute(stmt).mappings()
    amounts, transactions = {}, []
    for row in result:
        if not amounts:
            amounts = {k: int(row[k] or 0) for k in ("opening", "credits", "debits", "closing")}
        if row["id"] is not None:
            transactions.append(item({k: row[k] for k in rows.c.keys()}))
    return amounts, transactions


@router.get("/statement.pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def pdf_statement(start: date, end: date, uid=Depends(owner), db=Depends(get_db)):
    """Inclusive Lagos dates. Opening and closing balances cover the salary account only."""
    from app.services.statement_pdf import render_statement
    amounts, rows = statement_data(db, uid, start, end)
    pdf = render_statement(start, end, amounts, rows)
    return download(pdf, "application/pdf", f"paysplit-{start}-{end}.pdf")


@router.get("/{transaction_id}")
def detail(transaction_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    t = records(uid)
    row = db.execute(select(t).where(t.c.id == transaction_id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Transaction not found")
    return item(row)


def naira(value):
    return f"NGN {value // 100:,}.{value % 100:02d}"


@router.get("/{transaction_id}/receipt", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def receipt(transaction_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    d = detail(transaction_id, uid, db)
    if not d["receipt_available"]:
        raise HTTPException(409, "Only confirmed or completed transactions have receipts")
    stream = BytesIO()
    page = Canvas(stream, pagesize=(540, 720))
    page.setTitle("PaySplit sandbox receipt")
    page.setFillColorRGB(.04, .17, .25)
    page.rect(0, 600, 540, 120, fill=1, stroke=0)
    page.setFillColorRGB(1, 1, 1)
    page.setFont("Helvetica-Bold", 20)
    page.drawString(32, 670, "PaySplit   /   Sandbox receipt")
    page.setFont("Helvetica", 11)
    page.drawString(32, 640, "TEST ONLY    |    No real funds moved")
    page.setFillColorRGB(.02, .37, .32)
    page.setFont("Helvetica-Bold", 22)
    page.drawString(32, 550, naira(d["amount_kobo"]))
    y = 510
    for label, key in [("Type", "kind"), ("Status", "status"), ("Reference", "reference"),
                       ("Recorded", "recorded_at"), ("From", "source"), ("To", "destination"),
                       ("Gross", "gross_kobo"), ("Fee deducted", "fee_kobo"),
                       ("Provider reference", "provider_reference")]:
        if d[key] is None:
            continue
        page.setFillColorRGB(.1, .2, .3)
        page.setFont("Helvetica-Bold", 10)
        page.drawString(32, y, label)
        page.setFont("Courier", 10)
        value = naira(d[key]) if key.endswith("_kobo") else d[key]
        for line in wrap(value, 57, break_on_hyphens=False):
            page.drawString(154, y, line)
            y -= 15
        y -= 15
    page.save()
    return download(stream.getvalue(), "application/pdf", f"paysplit-{transaction_id}.pdf")
