"""Paginated salary statements. Monetary values stay in integer kobo."""
from datetime import datetime
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

INK, TEAL, MUTED = "#123148", "#006C60", "#486477"
LABEL = {"bank_deposit": "Bank deposit", "wallet_funding": "Wallet funding", "transfer_refund": "Transfer refund", "salary": "Salary received", "wallet": "Wallet allocation",
         "beneficiary": "Beneficiary transfer", "wallet_return": "Wallet return"}


def money(kobo):
    whole, cents = divmod(abs(kobo), 100)
    return ("-" if kobo < 0 else "") + f"{whole:,}.{cents:02d}"


def render_statement(start, end, amounts, rows):
    buf = BytesIO()
    c = Canvas(buf, pagesize=A4)
    c.setTitle("PaySplit | Salary account statement")
    c.setAuthor("PaySplit")
    first, following = 9, 12
    pages = 1 + (max(0, len(rows) - first) + following - 1) // following

    def text(x, y, value, size=10, color=INK, bold=False, right=False, width=None):
        font = "Helvetica-Bold" if bold else "Helvetica"
        value = " ".join(str(value).split())
        if width and c.stringWidth(value, font, size) > width:
            while value and c.stringWidth(value + "...", font, size) > width:
                value = value[:-1]
            value += "..."
        c.setFont(font, size)
        c.setFillColor(color)
        (c.drawRightString if right else c.drawString)(x, y, value)

    def line(y):
        c.setStrokeColor("#D8E4E6")
        c.line(32, y, 563, y)

    fees = sum(r["fee_kobo"] or 0 for r in rows)
    pending = sum(r["amount_kobo"] for r in rows if r["status"] in ("pending", "retrying"))
    pos = 0
    for page in range(1, pages + 1):
        c.setFillColor(TEAL)
        c.rect(0, 834, 596, 8, fill=1, stroke=0)
        text(32, 794, "PaySplit", 21, TEAL, True)
        text(563, 796, "SANDBOX   /   NGN", 10, MUTED, True, True)
        text(32, 758, "Salary account statement", 21, INK, True)
        text(32, 735, f"{start:%d %b %Y}  to  {end:%d %b %Y}     |     Africa/Lagos (WAT)", 10, MUTED)
        y, count = 704, following
        if page == 1:
            c.setFillColor("#E9F5F1")
            c.roundRect(32, 641, 531, 74, 7, fill=1, stroke=0)
            for i, name in enumerate(("opening", "credits", "debits", "closing")):
                x = 45 + i * 132
                text(x, 690, name.upper(), 9, TEAL, True)
                value = money(amounts[name])
                text(x, 661, value, min(15, 113 / max(1, c.stringWidth(value, "Helvetica-Bold", 1))), INK, True)
            text(32, 616, f"Recorded fees already deducted: {money(fees)}", 10, MUTED)
            text(563, 616, f"Pending or retrying: {money(pending)}", 10, MUTED, right=True)
            text(32, 590, f"Transactions ({len(rows)})", 13, INK, True)
            y, count = 565, first
        for x, title in [(32, "DATE / TIME"), (124, "ACTIVITY"), (302, "STATUS"), (563, "AMOUNT (NGN)")]:
            text(x, y, title, 9, TEAL, True, x == 563)
        line(y - 9)
        if not rows:
            text(32, y - 42, "No transactions recorded for this period.", 11, MUTED)
        for r in rows[pos:pos + count]:
            y -= 28
            stamp = datetime.fromisoformat(r["recorded_at"])
            text(32, y, stamp.strftime("%d %b %Y"), 9, INK, True)
            text(32, y - 15, stamp.strftime("%H:%M:%S"), 9, MUTED)
            text(124, y, LABEL[r["kind"]], 10, INK, True)
            text(302, y, r["status"].replace("_", " ").capitalize(), 9, MUTED, width=116)
            text(563, y, money(r["amount_kobo"]), 10, INK, True, True)
            text(124, y - 15, "Ref  " + r["reference"], 8, MUTED)
            if r["fee_kobo"]:
                text(563, y - 15, "Fee " + money(r["fee_kobo"]), 8, MUTED, right=True)
            line(y - 23)
            y -= 22
        pos += count
        line(78)
        text(32, 60, "Balances exclude wallets. Pending allocations can reduce available funds before payout.", 9, MUTED)
        text(32, 43, "Statuses reflect the latest records. Amounts are shown in NGN.", 9, MUTED)
        text(563, 43, f"Page {page} of {pages}", 9, TEAL, True, True)
        c.showPage()
    c.save()
    return buf.getvalue()
