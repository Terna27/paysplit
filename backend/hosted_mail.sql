BEGIN;
CREATE SCHEMA IF NOT EXISTS paysplit_mail;
REVOKE ALL ON SCHEMA paysplit_mail FROM PUBLIC, anon, authenticated;
CREATE TABLE IF NOT EXISTS paysplit_mail.deliveries (
    id uuid PRIMARY KEY,
    state text NOT NULL,
    attempts integer NOT NULL,
    due timestamptz NOT NULL
);
ALTER TABLE paysplit_mail.deliveries ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON paysplit_mail.deliveries FROM PUBLIC, anon, authenticated;
COMMIT;
SELECT now() AS start_time;
