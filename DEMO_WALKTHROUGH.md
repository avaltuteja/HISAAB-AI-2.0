# HISAAB AI 2.0 — 5–7 minute academic demonstration

## Before presenting (owner setup)

Keep the application local. Seed operational demo records if needed with `.venv/bin/python -m backend.seed_demo`; this is idempotent and does not reset existing data. For an actual email demonstration, follow the Gmail setup in README: configure the ignored `.env` with an app password and an owner-controlled `EMAIL_TEST_RECIPIENT`, restart the backend, verify the recipient shown in Settings, test the SMTP connection, and explicitly enable live delivery. The application must be configured before the presentation. Automated tests do not send real messages. Without SMTP, demonstrate the same message in the local outbox.

## Timed script

### 0:00–0:45 — Business problem

“Indian wholesalers and distributors often extend credit to many business customers. They need to know which invoices are likely to be late, follow up consistently, and reconcile receipts without losing the original bank and gateway workflow. HISAAB AI brings those tasks into one local receivables workspace.”

Open **Overview**. Point out receivables, overdue, collections and high-risk exposure. Explain that these values are aggregated from the local operational database. Synthetic demo records are labeled; the amounts are illustrative, not customer financial history.

### 0:45–1:45 — Academic ML method and honest results

Open **AI Risk Intelligence → Model Performance**. Explain the target: whether an invoice was not fully paid by its due date, predicted at invoice issuance. Features include invoice amount and credit period plus customer payment history observable before issue time. The chronological training, validation and held-out test windows prevent future invoice outcomes from leaking into historical features. Training-only preprocessing and validation-based model selection/calibration were used.

State the actual provenance and results: the selected **Logistic Regression** was evaluated on 15,000 reproducibly generated synthetic invoice rows from 500 simulated customers, with 15 issue-time features. The test set contains 2,398 invoices. Test ROC-AUC is **0.6114**, PR-AUC **0.5718**, accuracy **0.5817**, precision **0.5788**, recall **0.4242**, F1 **0.4896**, and Brier score **0.2415**. Compared on validation data, customer historical late-rate baseline ROC-AUC was 0.6286, Logistic Regression 0.6339, Random Forest 0.6069, HistGradientBoosting 0.5735, and the global-rate baseline 0.5000. The model is not strong evidence of production performance; the data are synthetic, so real authorized historical data and independent evaluation are required.

Show the saved ROC, precision-recall and calibration curves, confusion matrix, and comparison chart. Explain that invoice predictions are issuance-time risk; known overdue outcomes are not shown as future predictions. Explanations are model feature perturbations, not causal claims.

### 1:45–2:45 — Customer and invoice prediction

Open **Customers**, inspect a clearly labeled synthetic customer, then create a dedicated presentation test customer using the owner’s test contact details if a new example is desired. Open **Invoices → Create invoice** and enter a unique invoice number, amount, issue date and credit period/due date. Save it as issued. Open the invoice detail and show its saved prediction, model version, timestamp and explanation. If local demo data already exists, select an eligible invoice instead of creating a duplicate.

### 2:45–3:30 — Collection prioritization and reminder

Open **Collection Centre** and select **High risk** or **Due soon**. Describe its transparent triage ranking: outstanding principal, issuance-time risk and overdue age; it is not expected loss. Select **Send reminder** on the presentation invoice. Inspect customer, invoice number, due date, current outstanding amount, instructions and contact details in the rendered preview. In demo mode queue it and inspect **Settings → Email Automation → Demo outbox**; no email was sent.

For optional live email, confirm that the previewed recipient is exactly the configured allowlisted test inbox, then select **Confirm and send email** and accept the browser confirmation. In a demo workspace the backend redirects to `EMAIL_TEST_RECIPIENT`, never to a synthetic customer address. Report success only if the UI shows SMTP accepted/sent; SMTP acceptance does not prove the recipient read the message. Automatic due-date scheduling is persistent, but the local backend must stay running. Simulated date advancement never sends mail.

### 3:30–4:30 — Partial payment and interest preview

Return to the invoice and record a verified partial payment (for example, half of its actual outstanding balance) with a transaction reference. Show that allocated payment reduces the outstanding principal and is reflected in customer and dashboard totals. Do not claim this is a bank settlement; payment allocation and gateway/bank reconciliation are separate.

Open **Settings → Interest** or the invoice interest preview. Interest is disabled by default. Explain that the preview uses Decimal simple-interest arithmetic on eligible remaining principal and accounts for partial-payment changes. Do not activate or approve a charge for the demonstration unless the business has verified applicable contract terms; this application does not determine legal entitlement.

### 4:30–5:15 — Full payment and reminder cancellation

Record a verified payment for the remaining principal. Show zero principal outstanding and that future reminders are suppressed/cancelled. A customer claim alone does not record a payment. The historical outbox remains available for audit.

### 5:15–6:15 — Existing reconciliation

Open **Reconciliation**. Load or inspect the existing sample gateway and bank statement data, run the existing matcher, and open a matched item and an item requiring review. Explain that its match confidence is a rule-based heuristic, not the invoice ML probability. A bank/gateway match is not automatically allocated to an invoice; only an explicitly verified association links a reconciliation reference to a payment.

### 6:15–6:45 — Close

Summarize: “The demo combines issuance-time late-risk triage, a persistent reminder queue, partial-payment-aware balances and the preserved reconciliation workflow. The evaluation is currently synthetic and modest, so the next research step is authorized real historical data, followed by new temporal validation before operational reliance.”

## Safe fallback

If Gmail setup or connectivity is unavailable, leave transport in demo mode and show the rendered outbox. Do not claim a real email was sent. Avoid changing the system clock or using date simulation as a delivery trigger.
