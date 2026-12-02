# HISAAB AI 2.0

**Predict. Remind. Collect. Reconcile.**

HISAAB AI is a local-first receivables and collection workbench for Indian B2B sellers. It brings invoice operations, payment allocation, collection follow-up and an experimental invoice payment-risk model into one workspace. The original deterministic gateway-to-bank reconciliation workflow remains available as a separate capability.

> **Demo and research status:** This project runs as a single-organization local demo with no authentication or tenant access controls. Its payment-risk model was evaluated on simulated data only and has modest performance. Gmail SMTP delivery is optional and has not been verified against a live Gmail account. Do not expose the app publicly or rely on its model for credit decisions.

## The business problem

Small and mid-sized B2B teams often track invoices, payment promises, reminders and settlement evidence across separate spreadsheets and tools. That makes it harder to see what is overdue, choose the next collection action and reconcile incoming funds.

HISAAB AI provides one local workbench for those tasks. It records invoices and payments, derives outstanding principal from valid allocations, prioritizes collection work, tracks promises and reminders, and offers an issuance-time late-payment risk estimate as an experimental decision aid. A separate rules-based engine continues to reconcile gateway exports against bank statements.

## Features

- Receivables overview with aging, exposure, collection and priority summaries.
- Customer and invoice management, invoice lifecycle tracking and detailed invoice views.
- Payment recording and allocation with INR `Decimal`/SQL `Numeric` arithmetic; outstanding principal is derived from valid settled allocations.
- Invoice risk predictions based on information observable at invoice issuance, with model version and probability recorded for review.
- Collection queue with urgency explanations, reminder policies, local demo outbox, promise-to-pay tracking and audit events.
- Optional interest preview and separately approved interest accrual; interest is disabled by default and kept separate from principal.
- Aging and operational reports, CSV export and reconciliation references.
- Existing gateway and bank CSV ingestion, deterministic reconciliation, discrepancy investigation, manual resolution and audit trail.
- Local SQLite by default, with PostgreSQL support through `HISAAB_DATABASE_URL`.
- Safe demo email defaults and guarded optional Gmail-compatible SMTP integration.

## Architecture

```mermaid
flowchart LR
  UI[React 19 + TypeScript + Vite] -->|HTTP API| API[FastAPI]
  API --> REC[Receivables API]
  REC --> DB[(SQLAlchemy: SQLite or PostgreSQL)]
  REC --> ML[Local scikit-learn predictor]
  ML --> ART[Trusted local model artifact]
  REC --> OUT[Local reminder outbox]
  OUT -. optional, gated .-> SMTP[Gmail-compatible SMTP]
  API --> RE[Deterministic reconciliation engine]
  RE --> LEDGER[Existing reconciliation JSON and CSV inputs]
```

The reconciliation engine and receivables ledger remain distinct. The app does not automatically convert a reconciliation match into a payment allocation. Users can link a reconciliation reference to a recorded payment explicitly.

```mermaid
sequenceDiagram
  participant User
  participant Web as React workspace
  participant API as FastAPI
  participant Ledger as Receivables database
  participant Model as Local risk model
  User->>Web: Create invoice
  Web->>API: Invoice request
  API->>Ledger: Save invoice and issuance-time facts
  API->>Model: Predict from issuance-time features
  Model-->>API: Late-payment probability and model version
  API->>Ledger: Save prediction record
  API-->>Web: Invoice and prediction
```

## Machine-learning methodology and results

The research pipeline in `ml/` generates invoice histories and compares a global late-rate baseline, a smoothed customer-history baseline, Logistic Regression, Random Forest and HistGradientBoosting. Features cover invoice amount and terms, issuance calendar signals, and customer payment history known at the prediction date. The target is whether an invoice is not fully settled by its due date.

The checked-in v2 dataset has 15,000 **synthetic, simulated** invoice rows for 500 simulated customers. It is generated with seed `20261125`; it contains no real customer payment history. The chronological training, validation and test periods are separated, and rows whose outcomes had not matured by the relevant cutoff are excluded. Preprocessing is fitted on training data; model selection and sigmoid calibration use validation data only. The held-out test period is not used for selection. Further detail is in [the model card](docs/MODEL_CARD.md) and machine-readable [evaluation report](artifacts/model_evaluation_v2.json).

Validation comparison at the saved 0.5 threshold:

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| Global late-rate baseline | 0.540 | 0.000 | 0.000 | 0.000 | 0.500 | 0.460 | 0.248 |
| Customer history baseline | 0.601 | 0.568 | 0.553 | 0.560 | 0.629 | 0.584 | 0.236 |
| **Logistic Regression (selected)** | **0.602** | **0.605** | 0.385 | 0.471 | **0.634** | **0.596** | **0.235** |
| Random Forest | 0.585 | 0.588 | 0.327 | 0.420 | 0.607 | 0.567 | 0.240 |
| HistGradientBoosting | 0.564 | 0.541 | 0.330 | 0.410 | 0.573 | 0.527 | 0.249 |

Selected model held-out synthetic test results (2,398 rows): accuracy **0.582**, precision **0.579**, recall **0.424**, F1 **0.490**, ROC-AUC **0.611**, PR-AUC **0.572**, and Brier score **0.241**. These are modest results on simulated data, not evidence of real customer performance. The predictor is an experimental collection-prioritization aid, not an underwriting or credit-bureau score. No metrics are fabricated or inferred from live users.

Recreate the synthetic dataset and evaluation artifacts with:

```bash
.venv/bin/python -m ml.generate_data --output data/ml/synthetic_invoices_v2.csv --seed 20261125
.venv/bin/python -m ml.train --data data/ml/synthetic_invoices_v2.csv --output-dir artifacts
```

## Technology stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Recharts and Lucide React.
- **Backend:** Python, FastAPI, SQLAlchemy and SQLite; PostgreSQL is supported by connection URL.
- **ML:** pandas, NumPy and scikit-learn; CPU-only training and inference.
- **Email:** Python standard-library SMTP with STARTTLS, disabled by default.
- **Tests:** pytest and focused receivables, ledger, model and reconciliation coverage.

## Install and start

Prerequisites: Python 3.10 or newer, Node.js 18 or newer, and npm. Dependencies are intentionally not installed automatically by the startup script.

1. Create and activate a Python virtual environment, then install backend dependencies:

   ```bash
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

2. Install frontend packages:

   ```bash
   cd frontend && npm ci && cd ..
   ```

3. Copy `.env.example` to `.env` only if you need local configuration. Keep `.env` private; it is ignored by Git. The default database is `data/hisaab_v2.sqlite3` and the default email transport is the local demo outbox.

4. Start the backend and frontend:

   ```bash
   ./start.sh
   ```

   Open the app at <http://127.0.0.1:5173>. The FastAPI docs are at <http://127.0.0.1:8000/docs>.

The startup command initializes the local schema without resetting existing data. To create the separate synthetic operations demo fixtures, run `.venv/bin/python -m backend.seed_demo`. Reset is explicitly limited to `DEMO-*` fixtures and requires `.venv/bin/python -m backend.seed_demo --reset-demo --confirm`.

## Optional Gmail SMTP configuration

Reminders stay in the local demo outbox unless live delivery is deliberately configured. For Gmail, enable Google 2-Step Verification and create a Google App Password. Copy `.env.example` to the ignored `.env`, then set `SMTP_USERNAME` to the sending Gmail address, `SMTP_APP_PASSWORD` to the App Password, and `EMAIL_TEST_RECIPIENT` to an inbox you control. Set `EMAIL_TRANSPORT=smtp` and `EMAIL_LIVE_ENABLED=true`, then restart the backend. Never use your regular Gmail password or commit `.env`.

In Settings → Email Automation, test the SMTP connection, inspect the configured test recipient and explicitly enable live delivery in the app. The test-email action asks for confirmation. In the demo workspace, real messages are redirected to `EMAIL_TEST_RECIPIENT`; synthetic customer addresses are never contacted. Simulated date advancement does not dispatch mail. **Live email delivery has not been verified for this project**, so confirm behavior with a controlled inbox before relying on it. Tests use mocked SMTP and do not send email.

## Demonstration workflow

1. Start with the overview and inspect aging, exposure and collection priorities.
2. Create a customer and invoice; review its issuance-time risk estimate and explanation.
3. Open Risk Intelligence to inspect the synthetic evaluation and comparison metrics.
4. Review the collection queue, preview a reminder and inspect the demo outbox.
5. Record a partial payment and verify that outstanding principal changes from allocated payments.
6. Add a promise to pay and inspect its effect on routine reminder scheduling.
7. Use interest preview only after recording the required contractual attestation; approve an accrual separately if appropriate.
8. Open Reconciliation and use your own safe sample gateway and bank files to inspect the independent matching workflow.

See [DEMO_WALKTHROUGH.md](DEMO_WALKTHROUGH.md) for detailed presentation steps. Do not publish or upload the repository's excluded local reconciliation records.

## Limitations and future scope

- The demo supports one organization and has no authentication or tenant access controls; it is not production-ready and must not be exposed publicly.
- Operational data is local. There is no production migration, backup, monitoring or deployment system.
- Model results are synthetic-only and modest. Representative, properly authorized historical data and independent temporal validation are needed before operational reliance.
- Reminder delivery defaults to a local outbox. Gmail SMTP configuration is guarded but live delivery remains unverified.
- Future work could add authentication and organization isolation, governed imports, production-grade migrations and monitoring, user-specific reminder workflows, and evaluation on consented, representative, mature invoice outcomes.

## Repository map

- `backend/` — FastAPI APIs, reconciliation engine, receivables domain, SQLAlchemy models and demo seeding.
- `frontend/` — React application and reconciliation/receivables workspaces.
- `ml/` — synthetic data generation, chronological training and prediction code.
- `artifacts/` — safe synthetic v2 model bundle, model card and evaluation report.
- `docs/` — architecture, API, demo and model documentation.
- `tests/` — focused backend and domain tests.

## License

No license is currently included. All rights reserved unless the repository owner adds a license.
