# PaySplit | Tool choices

| Tool | Why I used it |
| --- | --- |
| JavaScript, React, React Router and CSS | Reusable forms, route-based screens and shared components keep the customer and administrator workflows consistent. |
| Vite and npm | A development proxy and production build make it possible to test the client against either the local or hosted API. |
| Python 3.12, FastAPI and Pydantic | Typed validation and generated OpenAPI documentation make the API contract easy to inspect and test. |
| Supabase Auth and PostgreSQL | Auth handles sign-in and email recovery. PostgreSQL transactions, locks and unique constraints protect the ledger and split history. |
| SQLAlchemy and Alembic | The models and versioned migrations make changes to the financial data structure reviewable. |
| Dojah | Identity and liveness checks support the Nigerian onboarding flow. |
| Kora | The primary sandbox supports virtual collection accounts, deposit simulation, beneficiary resolution and transfer status checks. |
| Monnify and HePaid | Earlier integrations exercised card checkout and virtual account collection. Historical transactions remain identifiable by provider. |
| Zoho ZeptoMail | Supabase uses SMTP for authentication emails. The hosted worker uses HTTPS for selected demo alerts, avoiding outbound SMTP restrictions on Render Free. |
| Cloudflare Pages and Render | Pages serves the frontend and proxies API requests. Render hosts FastAPI and the sandbox workers. Idle sleep can delay the next request. |
| ReportLab and Python CSV | Receipts and downloadable statements use stored transaction records. The PDF receipt masks the beneficiary account. |
| pytest, Node test runner and GitHub | Automated checks cover split arithmetic, authorisation, duplicate events, payout recovery and API mappings. Pull requests group each change for review. |
| ChatGPT and Codex | AI assistance supported implementation, troubleshooting, tests and documentation. Sandbox results were checked separately against the deployed application. |
