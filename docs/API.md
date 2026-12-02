# Local API guide

OpenAPI/Swagger is served at `http://127.0.0.1:8000/docs`.

## Receivables

- `GET /api/dashboard` — live workspace aggregates and priority items.
- `GET/POST /api/customers`, `GET/PATCH /api/customers/{id}`, `POST /api/customers/{id}/archive`.
- `GET/POST /api/invoices`, `GET/PATCH /api/invoices/{id}`, cancellation, CSV template/preview/import.
- `GET/POST /api/payments` — record settled verified receipts with one or more invoice allocations.
- `GET /api/collection` — sorted queue with reasons and separate heuristic triage score.
- `GET/POST /api/promises`, reschedule endpoint, and invoice/customer histories.
- `POST /api/reminders/run` — create persistent due reminder events and local outbox previews. `GET /api/reminders/outbox` inspects messages; no live mail transport is configured.
- `POST /api/reminders/simulate?days_offset=1` — date simulation preview with no clock change or persistence.
- `GET /api/models/health`, `/metadata`, `/comparison`, `/metrics`; `POST /api/predictions/invoice/{id}` and `/api/predictions/batch`.
- `GET /api/interest/policies`, `POST /api/interest/preview`, policy create/activation, explicit charge approval and audited adjustment.
- `GET /api/reports/{aging|customers|invoices|payments|reminders|promises|interest|risk|reconciliation}` and `/csv` exports.
- `GET/PATCH /api/settings`; `POST /api/demo/seed`; `POST /api/demo/reset?confirm=true` only resets `DEMO-*` rows in the designated demo workspace.
- `POST /api/reconciliation/references` explicitly associates a valid original reconciliation transaction with a payment/invoice.

The original reconciliation endpoints and request/response structures remain available alongside these endpoints.

All API access is local single-workspace demo access, not authenticated production access. CSV upload limit: 2 MB for invoice imports; reconciliation upload is separately capped at 5 MB per file.
