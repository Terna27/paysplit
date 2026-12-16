"""ZeptoMail sandbox adapter. Running this module only prints a local preview."""
import argparse
import os
import smtplib
import ssl
from email.message import EmailMessage
from html import escape

from dotenv import load_dotenv
from email_validator import validate_email

HOST = "smtp.zeptomail.com"
TEMPLATES = {
    "bank_deposit": ("Bank transfer received", "Your sandbox bank transfer reached your linked wallet. Sign in to check your balance."),
    "peer_received": ("Money received via PayTag", "A PaySplit user sent money to your linked wallet. Sign in to check your balance and notifications."),
    "peer_sent": ("Money sent via PayTag", "Your payment to another PaySplit user is complete. Sign in to check your balance and notifications."),
    "payday_reminder": ("Your payday is approaching", "Check your active rules and wallet priorities before your next expected payday."),
    "transfer_completed": ("Transfer completed", "Your beneficiary transfer is complete. Open Transactions to view the receipt."),
    "transfer_failed": ("Transfer failed", "The transfer failed. Check the transaction status and your salary balance before trying again."),
    "transfer_reversed": ("Transfer reversed", "The beneficiary transfer was reversed. Review the returned funds in your salary account."),
    "monthly_summary": ("Monthly split summary ready", "Sign in to PaySplit to review your monthly salary splits and transfer statuses."),
    "welcome": ("Welcome to PaySplit", "Your profile is ready. Sign in to finish setting up your salary account."),
    "verification_approved": ("Verification approved", "Your identity verification was approved."),
    "verification_rejected": ("Verification update", "Your verification was unsuccessful. Sign in to review the next steps."),
    "salary_received": ("Salary received", "Your salary payment was recorded. Sign in to review the transaction."),
    "split_review": ("Review your salary split", "Your split needs attention. Please check your split history."),
    "split_pending": ("Transfers pending", "Some transfers are still pending. Check your split history for updates."),
    "split_completed": ("Salary split complete", "Your split is complete. Sign in to see your allocations."),
    "split_incomplete": ("Salary split update", "Some allocations were skipped. Please review your split history."),
    "insufficient_funds": ("Allocation skipped", "Available funds could not cover a split rule. Please review your allocations."),
}


def render(kind):
    title, body = TEMPLATES[kind]
    html = f"""<!doctype html><html lang="en"><body style="margin:0;background:#f4f7fb">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:24px 12px">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
      style="max-width:560px;background:#fff;border:1px solid #e2e8f0;border-radius:16px;font:16px Arial,sans-serif">
    <tr><td align="center" style="background:#050a12;color:#fff;padding:26px;border-radius:16px 16px 0 0">
    <strong style="font-size:28px">Pay<span style="color:#099cf5">Split</span></strong>
    <div style="font-size:13px;color:#cbd5e1;margin-top:8px">Take control of your salary</div></td></tr>
    <tr><td style="padding:30px;color:#101828">
    <strong style="color:#075985;font-size:12px">SANDBOX · TEST EMAIL</strong>
    <h1 style="font-size:23px;line-height:30px">{escape(title)}</h1>
    <p style="color:#475467;line-height:24px">{escape(body)}</p>
    <p style="font-size:14px;color:#475467">This is a test notification. No real money moved.</p>
    <p style="line-height:24px">Regards,<br><strong>The PaySplit Team</strong></p></td></tr>
    <tr><td align="center" style="padding:20px;background:#f8fafc;color:#475467;font-size:13px;line-height:20px">
    PaySplit will never ask for your password, PIN or verification code by email.</td></tr>
    </table></td></tr></table></body></html>"""
    return title, body, html


def address(value):
    if not value.isascii() or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid email address")
    return validate_email(value, check_deliverability=False).normalized


def send_test(kind):
    """Explicit test only. No recipient argument and no customer lookup."""
    load_dotenv()
    if os.getenv("PAYSPLIT_SMTP_TEST") != "enabled":
        raise RuntimeError("SMTP test disabled")
    sender = address(os.environ["PAYSPLIT_SMTP_FROM"])
    recipient = address(os.environ["PAYSPLIT_SMTP_TEST_TO"])
    password = os.environ.get("PAYSPLIT_SMTP_PASSWORD")
    port = int(os.getenv("PAYSPLIT_SMTP_PORT", "587"))
    if not sender.endswith("@talentnation.ai") or not password or port not in (465, 587):
        raise ValueError("Check approved sender, password and SMTP port")
    title, body, html = render(kind)
    msg = EmailMessage()
    msg["From"] = f"PaySplit NG <{sender}>"
    msg["To"] = recipient
    msg["Subject"] = "[PaySplit Test] " + title
    msg.set_content("Sandbox test. No real money moved.\n\n" + body)
    msg.add_alternative(html, subtype="html")
    context = ssl.create_default_context()
    connection = (smtplib.SMTP_SSL(HOST, port, timeout=15, context=context)
                  if port == 465 else smtplib.SMTP(HOST, port, timeout=15))
    smtp = connection.__enter__()
    try:
        if port == 587:
            smtp.starttls(context=context)
        smtp.login("emailapikey", password)
        smtp.send_message(msg)
    finally:
        # A failed QUIT after SMTP acceptance must not trigger another send.
        try:
            connection.__exit__(None, None, None)
        except OSError:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preview by default. Send one sample only with explicit opt-in.")
    parser.add_argument("kind", choices=sorted(TEMPLATES))
    parser.add_argument("--send-sample", action="store_true")
    args = parser.parse_args()
    if args.send_sample:
        send_test(args.kind)
        print("Sample accepted by SMTP. Check your test inbox.")
    else:
        print(render(args.kind)[2])
