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
    html = f"""<!doctype html><html lang="en"><body style="background:#eef5f6;padding:24px">
    <main style="max-width:520px;margin:auto;background:white;padding:32px;font:16px/1.6 Arial;color:#14344a">
    <b style="color:#007465">PaySplit</b><h1 style="font-size:24px">{escape(title)}</h1>
    <p>{escape(body)}</p><hr><small>PaySplit will never ask for your password or PIN by email.</small>
    </main></body></html>"""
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
    msg["From"] = f"PaySplit <{sender}>"
    msg["To"] = recipient
    msg["Subject"] = "[PaySplit Test] " + title
    msg.set_content("Test only. No account changes occurred.\n\n" + body)
    msg.add_alternative(html.replace("<main ", "<p>Test only. No account changes occurred.</p><main "), subtype="html")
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
    parser = argparse.ArgumentParser(description="Preview only. No email is sent.")
    parser.add_argument("kind", choices=sorted(TEMPLATES))
    print(render(parser.parse_args().kind)[2])
