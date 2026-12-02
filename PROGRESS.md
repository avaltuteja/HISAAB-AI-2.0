# HISAAB AI 2.0 implementation status

Updated: 2026-11-26. This status records implementation and verification performed in the local development environment. The application is an academic local demo, not a production service.

## Implemented
- Preserved the original gateway/bank reconciliation engine and data. Existing reconciliation views and API remain available; heuristic match confidence is distinct from ML probability.
- Added SQLAlchemy receivables schema, SQLite default/PostgreSQL URL configuration, foreign keys and constraints, idempotent initialization, an additive schema revision, and Decimal allocation/outstanding helpers.
- Added customer and invoice CRUD, CSV template/preview/import/export, payment recording and split allocations, duplicate checks, dashboard aggregates, collection priorities, reports, settings, reconciliation references and audit-related records.
- Added issue-time invoice prediction APIs, batch support, saved model metadata/metrics and feature perturbation explanations.
- Added persistent reminder events with idempotency and local rendered-message outbox; no real messages are sent. Added reminder preview/simulation, promise-to-pay workflows, and interest policy/preview/approval workflows. Interest is disabled by default.
- Added responsive receivables workspaces for overview, customers, invoices, AI risk, collection queue, reports and settings while retaining existing reconciliation screens.
- Added a reproducible 15,000-row / 500-customer synthetic research dataset and a separate idempotent operational demo seed (50 customers, 240 invoices). Existing research dataset files were retained.
- Added historical CSV validation/import with explicit provenance attestation, documentation, `.env.example`, `start.sh`, API/architecture/demo docs and model card.

## Machine-learning results (actual saved run)
- Selected: Logistic Regression with training-only preprocessing and validation-only sigmoid calibration.
- Compared: global late-rate baseline, customer historical late-rate baseline, Logistic Regression, Random Forest and HistGradientBoosting.
- Source: locally generated synthetic data (`ml/generate_data.py`), seed `20261125`; 15,000 invoice rows, 500 simulated customers, 15 issue-time features. No verified real historical invoice dataset was present or downloaded.
- Chronological splits: 9,680 train, 1,897 validation, 2,398 test. Training/validation labels must be mature by their respective cutoffs; test is held out from model choice/calibration.
- Held-out synthetic test: accuracy 0.582, precision 0.579, recall 0.424, F1 0.490, ROC-AUC 0.611, PR-AUC 0.572, Brier 0.241. Simulated masked-history cold-start ROC-AUC 0.533 / Brier 0.250; naturally cold-start test rows: 0.
- See `artifacts/model_evaluation_v2.json` for full metrics, comparison, confusion matrix, calibration and curves. These results do not establish real-world predictive performance.

## Verification performed
- `.venv/bin/python -m compileall -q backend ml tests`: passed.
- `.venv/bin/python -m pytest -q`: 18 passed, including the model API contract and prediction explanation.
- `frontend/npm run build`: passed (Vite reports a large main JS chunk warning).
- `frontend/npm run lint`: exited 0 with warnings; includes pre-existing warnings and some new React purity/effect warnings.
- SQLite schema initialization/migration and temporary database workflows were covered by tests. Default `data/hisaab_v2.sqlite3` was initialized and seeded with the operational demo; second seed behavior was tested on a temporary DB.
- FastAPI OpenAPI generation succeeded (52 paths). Uvicorn logged successful application startup. HTTP loopback request verification could not be completed in this sandbox, so the running server's routes were not end-to-end transport-tested here.
- Original reconciliation files were checked against the pre-upgrade archive in the prior phase and remain unchanged.
- `.git` is empty/unusable in this checkout, so a branch/Git checkpoint could not be created. The pre-upgrade archive remains at `/tmp/hisaab-ai-pre-v2-20261125.tar.gz`.

## Runtime crash follow-up (2026-11-26)
- Root cause of AI Risk Intelligence blanking: `/api/models/metadata` omitted `validation_permutation_importance` from its selected response fields, but `RiskPage` called `.slice()` on it unconditionally. The endpoint now returns that field and dataset SHA; the frontend uses typed contracts and normalizes optional arrays before charting.
- Risk metrics and model comparison contract were checked against saved artifacts. Tests verify curves, confusion matrix, comparison entries and a real trained-artifact prediction with its explanation.
- Dashboard high-risk exposure is genuinely ₹0 in the seeded workspace under its ≥70% cutoff: 240 saved invoice predictions exist, 90 open invoices qualify for future-risk exposure, and their maximum prediction is 62.692%. No threshold change or model retraining was made. The KPI now explains this cutoff when there are no matching invoices.
- Added a page-level React error boundary so a workspace render failure leaves the app shell and navigation usable. Overview and notification lists now normalize API arrays; other `.slice()` usages were reviewed and are on local arrays or optional-chained data.
- Vite and `start.sh` now both bind the frontend to `127.0.0.1`. `localhost` may resolve to IPv6 `::1` on this machine while the upgraded server uses IPv4 loopback; a stale app bound to the other address can therefore appear at the same port. The canonical project URL is `http://127.0.0.1:5173`. No stale listener was visible in this environment.
- Follow-up verification: 18 backend tests passed; TypeScript and production build passed; lint exits 0 with 7 remaining React lifecycle/Fast Refresh warnings in async data-loading effects and context providers. The bundle-size advisory remains. `start.sh` launched Uvicorn successfully, but Vite could not bind `127.0.0.1:5173` (`listen EPERM`) under this sandbox. HTTP requests were refused and no browser surface was available for UI verification.

## Optional Gmail SMTP delivery (2026-11-26)
- Added standard-library SMTP STARTTLS transport with multipart plain-text/HTML HISAAB AI reminders, Gmail configuration via environment, a safe demo outbox default, dual environment/application live gates, and a configured allowlist redirect for all demo-workspace real delivery.
- Added connection-only SMTP test, explicitly confirmed allowlisted test email, editable payment instructions, safe template preview, reminder-now preview/confirmation in Collection Centre, persistent sent/failed history, retry handling, and checks for payment/dispute/promise suppression. Scheduled dispatcher sends at most one due message per minute; backend must remain running. Simulation remains preview-only.
- Added mocked SMTP test coverage. No real email was sent during implementation or tests. SMTP exceptions store only their class, and API settings omit credentials. `.env` is ignored; `.env.example` contains no credentials.
- Added Gmail setup and safe delivery guide in README and `DEMO_WALKTHROUGH.md`.
- Verified after implementation: `.venv/bin/python -m compileall -q backend ml tests` passed; `.venv/bin/python -m pytest -q` passed (23 tests, including a settings-secret exposure check); `cd frontend && npm run build` passed (TypeScript project build plus Vite production build); `npm run lint` exited 0 with 6 warnings in pre-existing context/data-loading code. The new email flow introduces no reported lint warning.
- Runtime: Uvicorn started successfully against a fresh temporary SQLite database and completed FastAPI startup. HTTP loopback requests were denied by the sandbox (`Operation not permitted`), so live route transport and browser verification could not be performed. SMTP was tested with mocked SMTP only; no real email or Gmail connection was attempted.
- Owner setup remains: Google account with 2-Step Verification and App Password, owner-controlled test inbox, and manually configured ignored `.env`. The automated suite does not send real messages.

## Incomplete / known limitations
- No authentication, user session, or tested organization-level authorization; single-organization local demo only.
- Schema setup has a small additive revision mechanism; no Alembic migration history or production deployment procedure.
- HTTP route transport, Vite local port binding and browser UI automation were blocked/unavailable in this environment. Model endpoint functions were tested directly, but browser-driven E2E verification remains outstanding.
- SMTP connectivity and delivery were not verified against a real Gmail account (intentionally; no real message was sent). Owner must provide their own Gmail App Password and test inbox in ignored `.env`. Gmail account restrictions, network availability and recipient spam filtering remain external. A process crash during SMTP acceptance can leave an event `sending`, requiring manual review; delivery cannot guarantee exactly-once behavior over SMTP.
- Interest policy requires explicit agreement attestation but legal applicability remains for the business to verify. No automatic debit or compounding.
- Model performance is modest and synthetic-only. A representative, authorized real dataset and independent temporal validation are required before operational reliance. Risk explanations are feature perturbations, not causal attributions.
- Seven React lifecycle/Fast Refresh lint warnings and the frontend bundle-size warning remain; one large workspace file should be split as follow-up maintenance.

## Start and demo

```bash
./start.sh
# Web: http://127.0.0.1:5173
# API docs: http://127.0.0.1:8000/docs

# Idempotently add synthetic operational records:
.venv/bin/python -m backend.seed_demo

# Retrain from the explicitly synthetic dataset:
.venv/bin/python -m ml.train --data data/ml/synthetic_invoices_v2.csv --output-dir artifacts

# Checks:
.venv/bin/python -m pytest -q
cd frontend && npm run build && npm run lint
```

See README and `docs/DEMO_GUIDE.md` for manual setup, demo workflow, data ingestion, model limitations and settings details.
