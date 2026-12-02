# Guided presentation workflow

1. Start the app with `./start.sh`, then seed fixtures using `source .venv/bin/activate && python -m backend.seed_demo`.
2. Open Overview: dashboard totals, aging, collection trends, exposure and priorities are computed from the SQLite records.
3. Open Customers and inspect a synthetic customer profile; add a customer with **Add customer**.
4. Open Invoices and create an invoice. The service derives a due date from customer credit terms when omitted and stores an issuance-time model version/probability if the local artifact is available.
5. Open AI Risk Intelligence and review test metrics, comparison, calibration, ROC/PR plots and validation permutation importance. The model card and charts identify synthetic-only evaluation.
6. Open an invoice detail and inspect sensitivity explanations. They show one-feature probability change versus training medians; they are descriptive, not causal.
7. Open Collection Centre. Each row explains urgency; the priority score ranks follow-up work and is not expected loss.
8. Run the reminder scheduler. In default demo mode inspect rendered messages under Settings → Email Automation → Demo outbox. Optional Gmail delivery and the allowlisted test-recipient workflow are described in README; tests never send real email. Use **Simulate +1 day** for a non-persistent date preview that never triggers email delivery.
9. Record a partial payment and confirm the principal balance changes. Add a promise to pay; the scheduler suppresses routine reminders while that promise remains valid.
10. Review an interest preview only after creating a policy with an explicit contractual terms attestation. Policies are disabled at creation; charges require separate approval and remain separate from invoice principal.
11. Open Reconciliation, use the original sample gateway and bank CSV files, inspect heuristic match confidence and resolve a transaction. The reconciliation engine is independent of invoice risk.
12. Open Reports for aging and CSV reports. All values use the current local database.

Demo names, addresses, references and invalid-domain email addresses are synthetic. The demo workspace redirects configured live sends to `EMAIL_TEST_RECIPIENT`; synthetic customer addresses must never be used for live delivery.
