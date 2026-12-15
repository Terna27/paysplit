# Kora sandbox salary deposits

Enable KORA_SANDBOX_ENABLED=true and KORA_PRIMARY_ENABLED=true on the backend.
Use a KORA_SECRET_KEY beginning with sk_test_. Keep credentials out of Git and frontend builds.
Keep KORA_DEMO_USER_ID and KORA_ACCOUNT_REFERENCE set to the existing demo binding.
Never reassign a reference to another employee.

Kora must send sandbox notifications to the backend's /webhooks/kora endpoint.
Only a verified charge credits the ledger. The admin submission response means Kora accepted
the simulation request. Check the payment reference in Kora Pay-ins and Admin → Salary Payments.
If an outcome is uncertain, check the existing payment before creating another simulation.
The same admin request ID cannot be submitted twice. A new review creates a new request ID.
Kora's simulation endpoint supplies no charge reference in its acknowledgement, so admin request
IDs are stored separately from verified provider references. Never match by amount alone.

## Acceptance checks

1. Check the demo employee's existing balances and history. The collection number should match
   the Kora dashboard. The existing salary ledger ID remains unchanged.
2. Sign in as a verified test user without a salary account and confirm sandbox account creation
   from KYC. Refresh and check that the same account is displayed. The backend supplies synthetic
   customer data and a sandbox BVN. A pending account keeps its reference on retry.
3. Use only active wallet rules. Open Admin → Users → Pay salary, review a whole-naira amount
   between NGN 100 and NGN 1,000,000, and confirm once. Refresh salary payments and compare
   the change in salary and wallet balances with the review. The rules at settlement time apply.
4. For a missed webhook, check the charge reference and employee account in Kora Pay-ins.
   From the backend directory, python3 -m app.kora_demo --reconcile CHARGE_REFERENCE
   rechecks the provider and posts a verified outstanding deposit. It can change sandbox balances.
   A successful duplicate returns duplicate. The --check and --simulate commands target the demo only.

## Scope and rollback

Existing non-demo HePaid accounts keep their original provider. To restore the previous
demo display and Monnify checkout, set KORA_PRIMARY_ENABLED=false and redeploy with the
previous Monnify configuration intact. Keep sandbox verification enabled for outstanding
charges. Already issued Kora accounts and recorded entries remain in place.
External beneficiary payouts and hosted email delivery are independent of this setting.
