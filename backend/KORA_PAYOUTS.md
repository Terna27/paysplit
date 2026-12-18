# Kora NGN payout exercise

The backend feature flag KORA_PAYOUTS_ENABLED defaults to false. Enable it only on the
sandbox service with KORA_PRIMARY_ENABLED, KORA_SANDBOX_ENABLED, a test secret and the existing Kora webhook.
Users with approved KYC and passed liveness can resolve and save test beneficiaries
before opening a salary account. Rule activation requires an active salary account.
Payouts use Kora sandbox salaries. Keep the original demo binding for the legacy
account. Configure PAYSPLIT_PEER_INBOXES for additional sandbox email recipients.
Ordinary bank entries remain subject to format checks and separate verification.

1. As a verified user, open My Wallet → Beneficiaries → Add Beneficiary.
2. Choose United Bank for Africa (033), enter 0000000000, and give the test beneficiary
   a unique nickname. Save. Check the returned verified name before activating any rule.
3. Keep the original family rule paused. Review a new fixed NGN 50,000 test rule at
   priority 3. Activating it affects future eligible sandbox salaries.
4. With the existing 20% savings and NGN 100,000 rent rules, a single NGN 500,000 salary
   should reserve NGN 50,000 for transfer, allocate NGN 200,000 to wallets and leave
   NGN 250,000 in salary. Check Kora Payouts, PaySplit Transactions, and notifications.
5. For the failure scenario pause the successful rule first. Use a separate Wema (035)
   test recipient with 0000000000 if Kora resolves it. A verified failed transfer releases
   the reservation. Do not force verification if Kora rejects the recipient.

The backend checks the database queue every 30 seconds while running. Suspended instances
resume processing after waking. Only Kora-funded jobs with a verified test recipient are
eligible. A timeout or ambiguous response leaves funds pending. The worker queries the
same reference with backoff and never automatically resubmits an uncertain transfer.
A signed transfer webhook triggers a lookup, never a new submission. To investigate an
unresolved job compare ps- followed by the allocation UUID without dashes in Kora Payouts.
Never edit ledger balances, resend a deposit or reset a job to resolve uncertainty.
Pause test rules and finish reconciling pending payouts before disabling the flag.
The existing test email worker must be running for email delivery.
