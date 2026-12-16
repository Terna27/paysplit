"""Read-only NGN sandbox activity. Salary amounts are net of provider fees."""
import csv
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO, StringIO
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import String, case, func, literal, select, union_all
from sqlalchemy.orm import aliased

from app.api.dashboard import WAT
from app.api.wallets import owner
from app.core.database import get_db
from app.models import (Beneficiary, Wallet, HePaidReceipt, LedgerAccount, LedgerEntry, SalaryAccount,
                        SalaryPayment, SplitAllocation, SplitExecution)

router = APIRouter(prefix="/transactions", tags=["Transactions"])
Kind = Literal["bank_deposit", "wallet_funding", "salary", "wallet", "beneficiary", "wallet_return", "transfer_refund"]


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
    funding = (select(l.id, literal("wallet_funding"), l.created_at, l.amount_kobo,
                      literal("completed"), literal("Wallet funding"), literal("Salary account"),
                      literal("wallet:") + func.replace(credit.wallet_id.cast(String), "-", ""),
                      None, None, None, None, l.id)
               .select_from(l).join(debit, l.debit_id == debit.id).join(credit, l.credit_id == credit.id)
               .where(l.user_id == uid, debit.user_id == uid, credit.user_id == uid,
                      debit.kind == "salary", credit.kind == "wallet", l.reference.startswith("fund:")))
    bank = (select(l.id, literal("bank_deposit"), l.created_at, l.amount_kobo,
                      literal("completed"), literal("Bank deposit"), literal("Kora sandbox"),
                      literal("wallet:") + func.replace(credit.wallet_id.cast(String), "-", ""),
                      None, None, None, None, l.id)
               .select_from(l).join(debit, l.debit_id == debit.id).join(credit, l.credit_id == credit.id)
               .where(l.user_id == uid, debit.user_id == uid, credit.user_id == uid,
                      debit.kind == "clearing", credit.kind == "wallet", l.reference.startswith("bank:psbank-")))
    return union_all(salary, allocations, returns, refunds, funding, bank).subquery()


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


def labelled(db, uid, rows):
    # Preserve stable IDs for filtering. Resolve current names only for this page.
    ids = {"wallet": set(), "beneficiary": set()}
    for row in rows:
        for field in ("source", "destination"):
            kind, _, key = row[field].partition(":")
            if kind in ids:
                try:
                    ids[kind].add(UUID(key))
                except ValueError:
                    pass
    labels = {}
    for kind, model in (("wallet", Wallet), ("beneficiary", Beneficiary)):
        if not ids[kind]:
            continue
        stmt = select(model).where(model.user_id == uid, model.id.in_(ids[kind]))
        for record in db.scalars(stmt):
            name = record.name if kind == "wallet" else record.nickname or record.account_name
            labels[f"{kind}:{record.id}"] = name or kind.title()
    for row in rows:
        for field in ("source", "destination"):
            value = row[field]
            kind = value.partition(":")[0]
            row[field + "_label"] = labels.get(value, kind.title() if kind in ids else value)
    return rows


def item(row):
    data = dict(row)
    stamp = data["recorded_at"]
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    data["recorded_at"] = stamp.astimezone(WAT).isoformat()
    if data["kind"] in ("wallet_funding", "bank_deposit"):
        data["destination"] = "wallet:" + str(UUID(data["destination"][7:]))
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
        q = q.where(c.destination.in_([f"wallet:{wallet_id}", f"wallet:{wallet_id.hex}"]) | (c.source == f"wallet:{wallet_id.hex}"))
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
    rows = [item(r) for r in db.execute(q.offset(offset).limit(limit)).mappings()]
    return labelled(db, uid, rows)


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
    return labelled(db, uid, [item(row)])[0]


def naira(value):
    return f"NGN {value // 100:,}.{value % 100:02d}"


@router.get("/{transaction_id}/receipt", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def receipt(transaction_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    d = detail(transaction_id, uid, db)
    if not d["receipt_available"]:
        raise HTTPException(409, "Only confirmed or completed transactions have receipts")
    rows = [("From", d["source_label"]), ("To", d["destination_label"])]
    b = None
    if d["kind"] == "beneficiary" and d["destination"].startswith("beneficiary:"):
        bid = UUID(d["destination"].split(":")[1])
        b = db.scalar(select(Beneficiary).where(Beneficiary.id == bid, Beneficiary.user_id == uid))
        if b:
            rows.extend([("Bank", b.bank_name), ("Account", "******" + b.account_number[-4:])])
    rows.append(("Description", d["description"]))
    if b and b.narration:
        rows.append(("Current recipient note", b.narration))
    stamp = datetime.fromisoformat(d["recorded_at"]).astimezone(WAT)
    rows.extend([("Recorded", stamp.strftime("%d %b %Y, %H:%M:%S WAT")),
                 ("PaySplit reference", d["reference"])])
    for label, key in (("Gross", "gross_kobo"), ("Fee deducted", "fee_kobo"),
                       ("Provider reference", "provider_reference")):
        if d[key] is not None:
            rows.append((label, naira(d[key]) if key.endswith("_kobo") else d[key]))
    pdf = render_receipt(d, rows)
    return download(pdf, "application/pdf", f"paysplit-{transaction_id}.pdf")


def render_receipt(d, rows):
    stream = BytesIO()
    page = Canvas(stream, pagesize=(540, 720))
    page.setTitle("PaySplit sandbox receipt")
    ink, muted, blue = "#101828", "#475569", "#38BDF8"

    def text(x, y, value, size=11, color=ink, bold=False):
        page.setFillColor(HexColor(color))
        page.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        page.drawString(x, y, value)

    def frame():
        page.setFillColor(HexColor("#081728"))
        page.rect(0, 626, 540, 94, fill=1, stroke=0)
        page.setFillColor(HexColor(blue))
        page.roundRect(34, 662, 26, 26, 5, fill=1, stroke=0)
        page.setStrokeColor(HexColor("#081728"))
        page.setLineWidth(3)
        page.line(33, 661, 61, 689)
        text(70, 668, "PaySplit", 21, "#FFFFFF", True)
        text(382, 672, "SANDBOX RECEIPT", 11, blue, True)
        text(34, 40, "TEST ONLY   /   No real funds moved", 10, muted, True)
        text(450, 40, f"Page {page.getPageNumber()}", 10, muted)
        page.setStrokeColor(HexColor("#E2E8F0"))
        page.setLineWidth(0.7)
        page.line(34, 66, 506, 66)

    frame()
    title = {"bank_deposit": "Bank deposit", "wallet_funding": "Wallet funding", "beneficiary": "Beneficiary transfer", "wallet": "Wallet allocation",
             "salary": "Salary received", "wallet_return": "Wallet return",
             "transfer_refund": "Transfer refund"}[d["kind"]]
    text(34, 582, title, 13, muted, True)
    text(34, 537, naira(d["amount_kobo"]), 27, ink, True)
    page.setFillColor(HexColor("#DCFCE7"))
    page.roundRect(408, 535, 98, 26, 13, fill=1, stroke=0)
    text(427, 544, d["status"].capitalize(), 11, "#166534", True)
    y = 482
    for label, value in rows:
        value = " ".join(str(value).split())
        lines = []
        for line in simpleSplit(value, "Helvetica", 11, 330):
            while page.stringWidth(line, "Helvetica", 11) > 330:
                n = 1
                while page.stringWidth(line[:n+1], "Helvetica", 11) <= 330:
                    n += 1
                lines.append(line[:n])
                line = line[n:]
            lines.append(line)
        if y - 15 * len(lines) < 80:
            page.showPage()
            frame()
            y = 580
        page.line(34, y + 22, 506, y + 22)
        text(34, y, label, 10, muted)
        for line in lines or ["-"]:
            text(174, y, line, bold=False)
            y -= 15
        y -= 26
    page.save()
    return stream.getvalue()
