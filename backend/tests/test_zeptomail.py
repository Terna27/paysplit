import smtplib
from unittest.mock import patch
import pytest
from app.providers import zeptomail as mail


@pytest.fixture
def smtp(monkeypatch):
    for key, value in {"TEST": "enabled", "FROM": "demo@talentnation.ai",
                       "TEST_TO": "tester@example.org", "PASSWORD": "fixture", "PORT": "587"}.items():
        monkeypatch.setenv("PAYSPLIT_SMTP_" + key, value)
    with patch.object(mail, "load_dotenv"), patch.object(smtplib, "SMTP") as plain, \
            patch.object(smtplib, "SMTP_SSL") as secure:
        yield plain, secure


@pytest.mark.parametrize("port", ["465", "587"])
def test_secure_delivery(smtp, monkeypatch, port):
    monkeypatch.setenv("PAYSPLIT_SMTP_PORT", port)
    mail.send_test("welcome")
    plain, secure = smtp
    factory, unused = (plain, secure) if port == "587" else (secure, plain)
    unused.assert_not_called()
    assert factory.call_args.args == ("smtp.zeptomail.com", int(port))
    client = factory.return_value.__enter__.return_value
    calls = [c[0] for c in client.method_calls]
    assert calls == (["starttls"] if port == "587" else []) + ["login", "send_message"]
    msg = client.send_message.call_args.args[0]
    assert msg["To"] == "tester@example.org" and msg["Subject"].startswith("[PaySplit Test]")
    assert msg.get_body(("plain",)) and msg.get_body(("html",))


def test_tls_failure_stops_login(smtp):
    client = smtp[0].return_value.__enter__.return_value
    client.starttls.side_effect = smtplib.SMTPNotSupportedError()
    with pytest.raises(smtplib.SMTPNotSupportedError):
        mail.send_test("welcome")
    client.login.assert_not_called()
    client.send_message.assert_not_called()


@pytest.mark.parametrize("key,value", [("TEST", ""), ("PASSWORD", ""), ("PORT", "25"),
                                       ("FROM", "test@example.org"), ("TEST_TO", "a@example.org\nBcc: b@example.org")])
def test_guardrails(smtp, monkeypatch, key, value):
    monkeypatch.setenv("PAYSPLIT_SMTP_" + key, value)
    with pytest.raises((RuntimeError, ValueError)):
        mail.send_test("welcome")
    for factory in smtp:
        factory.assert_not_called()


def test_preview_all(smtp):
    for kind in mail.TEMPLATES:
        title, body, html = mail.render(kind)
        assert title in html and body in html and "PaySplit" in html
    for factory in smtp:
        factory.assert_not_called()


@pytest.mark.parametrize("kind", ["salary_received", "split_completed", "payday_reminder",
                                  "transfer_completed", "transfer_failed", "transfer_reversed"])
def test_sandbox_alerts(smtp, kind):
    from app.email_worker import open_queue, enqueue, process_one
    db = open_queue(":memory:", "profile", "tester@example.org", "start")
    try:
        enqueue(db, [("one", kind), ("one", kind)])
        assert process_one(db, mail.send_test, 0) == "accepted"
        assert process_one(db, mail.send_test, 1) is None
        send = smtp[0].return_value.__enter__.return_value.send_message
        send.assert_called_once()
        msg = send.call_args.args[0]
        assert "PaySplit NG" in str(msg["From"])
        assert "SANDBOX" in msg.get_body(("html",)).get_content()
        assert "No real money moved" in msg.get_body(("plain",)).get_content()
    finally:
        db.close()
