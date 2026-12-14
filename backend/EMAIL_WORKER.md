# PaySplit sandbox email worker

Run from the backend directory with the virtual environment active.
Use one Ubuntu machine and one test profile. Keep the queue on local disk.

## Offline check

Run `python3 -m app.email_worker --demo`. It uses an in-memory queue and a fake sender.
No credentials or database connections are needed.

## Read-only check

Use the existing backend database settings for an authorized test environment.
Keep these settings only in the ignored backend .env file. Replace the placeholders.
Choose a fixed UTC start time before generating new test notifications.
Use the user UUID from Supabase Authentication, not a wallet ID.

```dotenv
PAYSPLIT_TEST_USER_ID=<test-profile-uuid>
PAYSPLIT_TEST_SINCE=<ISO-8601 timestamp with timezone>
PAYSPLIT_SMTP_TEST_TO=<your own approved test inbox>
PAYSPLIT_SMTP_PORT=587
PAYSPLIT_SMTP_TEST=disabled
```

Run `date -u +%FT%TZ` once to get a start time.
Run `python3 -m app.email_worker --status` to import supported events and print counts.
An empty dictionary means there are no matching jobs. This command writes only to local SQLite.
It binds the queue to that account, recipient and start time. Keep those values stable.

## Optional authorized sandbox delivery

Only after obtaining a replacement SMTP password and an approved full sender address,
set PAYSPLIT_SMTP_FROM and PAYSPLIT_SMTP_PASSWORD privately in .env. Set
PAYSPLIT_SMTP_TEST=enabled. Never use a personal Zoho login password.
Run `python3 -m app.email_worker --send-test` to attempt one due message.
Add `--watch` to poll every 30 seconds until Ctrl+C. This can send multiple test messages.
All messages are labelled as tests. No customer lookup or production delivery is enabled.

The worker reads existing in-app notifications, including verification, salary and split
events. It does not create events for registration, receipts or summaries.
It scans from the configured start time each poll, suitable for a low-volume sandbox.
Keep ~/.local/state/paysplit/test-mail.sqlite3 intact. Deleting it or switching machines
can replay events. Restart the worker after a database outage or reboot.

Accepted means SMTP accepted the message. Inbox delivery has not been confirmed.
Temporary SMTP refusals retry after 1, 2 and 4 minutes. Failed jobs stop.
Review jobs and interrupted sending jobs require manual reconciliation with the provider
before resending. SMTP cannot guarantee exactly-once delivery.
