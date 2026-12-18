# PaySplit

PaySplit helps people in Nigeria divide a salary between savings wallets, beneficiary payments and money they keep available. Users set the rules in advance. A verified deposit triggers the split.

[Open PaySplit](https://paysplit-edx.pages.dev) · [API documentation](https://paysplit-backend-a8ap.onrender.com/docs) · [Setup guide](docs/PaySplit-setup.md) · [Tool choices](docs/tool-choices.md)

**Sandbox only.** No real money moves. The backend runs on Render Free, so the first request after inactivity may take about a minute.

## Try a salary preview

Open **Split Rules** on a demo profile with the rules below. Enter `500000` as the example salary and select **Preview only**. This calculates the allocation without creating a deposit or sending a transfer.

| Destination | Rule | Amount |
| --- | --- | ---: |
| Emergency Fund | 20% of salary | ₦100,000 |
| Rent Wallet | Fixed | ₦100,000 |
| Family beneficiary | Fixed | ₦50,000 |
| Salary account | Remainder | ₦250,000 |
| **Total** | | **₦500,000** |

The dashboard shows salary and wallet balances. **My Wallet → Beneficiaries** shows outgoing transfers. **Transactions** provides individual payment details, eligible receipts and statement downloads.

## How it works

- **Web app** — React and Vite serve the customer and admin screens. Cloudflare Pages Functions proxy API requests to FastAPI.
- **Identity** — Supabase Auth handles sign-in and recovery. The backend checks account ownership, roles and verification status. Dojah provides identity and liveness checks.
- **Payments** — The backend verifies Kora sandbox deposits before processing active rules in priority order. Run Now handles eligible payments still awaiting a split.
- **Ledger** — PostgreSQL stores amounts in integer kobo. Each salary payment can have one split execution. Wallet credits are internal. Beneficiary funds stay reserved while the provider result is uncertain. Confirmed failures and reversals use compensating entries.
- **Notifications** — In-app alerts record financial events. The hosted worker sends selected alerts through Zoho's HTTPS API and tracks delivery attempts in PostgreSQL.

## Run locally

Use Python 3.12, Node.js 24, npm and an isolated Supabase test project. Start in the repository root.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

Follow the [environment and integration setup](docs/PaySplit-setup.md) to create a private `backend/.env`. Confirm that `DATABASE_URL` points to your test database before applying migrations. Keep credentials out of Git.

In the same terminal, run the backend tests and start the API.

```bash
python3 -m alembic upgrade head
python3 -m pytest -q
python3 -m uvicorn app.main:app --port 8000
```

In a second terminal, start from the repository root. Set the local API override explicitly because Vite otherwise uses the hosted backend.

```bash
cd frontend
npm ci
node --test tests/*.mjs
npm run build
PAYSPLIT_DEV_API=http://127.0.0.1:8000 npm run dev
```

Open the address printed by Vite. Check [local API health](http://127.0.0.1:8000/health) if the client cannot connect.

## Verification and limits

The sandbox walkthrough covered a verified salary deposit, automatic wallet allocations, a completed beneficiary payout, a masked PDF receipt and hosted email delivery. Automated tests also cover duplicate events, delayed provider responses, failed payouts and reversals using simulated responses.

Kora payouts are restricted to a configured demo profile and approved sandbox destinations. Hosted financial emails go to one configured test inbox. Background processing can pause while the free web service sleeps and resume on wake.

See the [setup guide](docs/PaySplit-setup.md) for webhook paths, sandbox flags and mail database setup. The [tool-choice writeup](docs/tool-choices.md) explains the technology decisions.

## Project Demonstration Video

Watch the PaySplit application demonstration to explore its features and functionality.

[Watch PaySplit Demonstration Video](https://drive.google.com/file/d/1LQ5HCqncudlHLLppBsKzHPLJ8gu88QoC/view?usp=sharing)












PaySplit Reviewer Access

The application is connected to sandbox payment and identity verification services. No real money is transferred.

Administrator account

URL — https://paysplit-edx.pages.dev/admin/login
Email — [Ternapeter9@gmail.com]
Password — [demopasswordd]

Customer account

URL — https://paysplit-edx.pages.dev
Email — [dooshimazar10@gmail.com]
Password — [demopasswordd]

To simulate a salary payment, sign in as an administrator, navigate to Users, select the verified demonstration customer and click Pay Salary. Review the configured split rules, enter an amount and confirm the sandbox deposit.