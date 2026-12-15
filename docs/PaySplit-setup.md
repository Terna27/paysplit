# PaySplit | Full-stack sandbox

[Web app](https://paysplit-edx.pages.dev) · [API health](https://paysplit-backend-a8ap.onrender.com/health) · [API documentation](https://paysplit-backend-a8ap.onrender.com/docs) · [Tool choices](tool-choices.md)

PaySplit distributes confirmed salary deposits according to a user's priority-ordered savings and beneficiary rules. All demonstrated payments use test funds.

## How a salary moves

1. The React client calls the same-origin Cloudflare Pages API proxy. FastAPI authenticates the user through Supabase and checks ownership, roles and verification requirements.
2. The Kora sandbox sends a signed pay-in event. The backend checks the provider transaction before crediting the collection account. A split execution belongs to one salary payment. Run Now can process eligible outstanding payments after review.
3. The engine calculates allocations in integer kobo. Wallet credits post internally. Beneficiary amounts are reserved while the provider result is pending. The worker records attempts and looks up uncertain transfers before finalising them. Confirmed failures and reversals use compensating ledger entries.
4. The dashboard and history read the stored activity. Users can download eligible receipts and date-filtered statements. In-app events also feed a restricted sandbox mail worker.

For example, a single NGN 500,000 deposit with a 20% emergency rule, NGN 100,000 rent rule and NGN 50,000 beneficiary rule leaves NGN 250,000 in salary. The two wallets receive NGN 200,000 together.

## Local setup

Use Python 3.12, Node.js 24, npm and a separate Supabase test project. Run the following from the repository root.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Create a private backend/.env. Set DATABASE_URL to a PostgreSQL SQLAlchemy connection string using the postgresql+psycopg driver. Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY for the same project. Configure email confirmation and password recovery in Supabase Auth. The recovery template must include the OTP token {{ .Token }}. Use ADMIN_USER_IDS only for authorised test administrators.

For the test database, review the migration target before upgrading. Run these in backend.

```bash
python3 -m alembic upgrade head
python3 -m alembic current
python3 -m pytest -q
python3 -m uvicorn app.main:app --port 8000
```

In another terminal from the repository root, explicitly select the local API. Without the override, Vite targets the hosted backend.

```bash
cd frontend
npm ci
node --test tests/*.mjs
npm run build
PAYSPLIT_DEV_API=http://127.0.0.1:8000 npm run dev
```

Open the URL printed by Vite. Configure the deployed Pages proxy in frontend/functions/api/[[path]].js if hosting a separate backend. Deploy frontend/dist with the Pages Functions directory and serve the FastAPI application from backend on Render.

## Integration setup and boundaries

- Dojah uses DOJAH_APP_ID, DOJAH_WIDGET_ID, DOJAH_SECRET_KEY and DOJAH_WEBHOOK_SECRET. Configure the public HTTPS backend callback at /webhooks/dojah. A fresh login does not grant approval.
- For Kora use KORA_SANDBOX_ENABLED=true, KORA_PRIMARY_ENABLED=true and a test-only KORA_SECRET_KEY. Configure /webhooks/kora on the public backend. See [account setup](../backend/KORA_SANDBOX.md) and [payout testing](../backend/KORA_PAYOUTS.md). Set KORA_DEMO_USER_ID and KORA_ACCOUNT_REFERENCE to a matching demo profile and test account. KORA_PAYOUTS_ENABLED=true enables restricted test payouts. Use only approved sandbox destinations.
- For hosted financial alerts, run backend/hosted_mail.sql once in the test project's SQL editor. Use its returned UTC timestamp for PAYSPLIT_TEST_SINCE. Configure PAYSPLIT_HOSTED_MAIL=enabled, PAYSPLIT_MAIL_TOKEN and PAYSPLIT_SMTP_TEST_TO on Render. The authorised sender is configured in backend/app/hosted_mail.py. Disable the local SMTP worker when hosted mail is enabled. Never commit environment files, tokens, identity documents or assessment credentials.
- Hosted alerts cover selected financial events for one demo user and one test inbox. The free web instance can sleep. Processing resumes when it wakes. Review uncertain deliveries before any resend. API acceptance alone does not prove inbox delivery.
- Tests use isolated provider responses. Separate sandbox checks demonstrated a completed beneficiary payout, a masked PDF receipt and hosted inbox delivery. Automated failure and reversal tests do not establish live-provider failure handling.
