# Architecture overview

```text
React + TypeScript + Vite (localhost:5173)
      │ same-origin /api proxy in development
FastAPI (localhost:8000)
      ├── Existing reconciliation API → rule-based engine → original JSON/CSV data
      └── Receivables API → SQLAlchemy → SQLite (PostgreSQL URL supported)
                ├── Customers / invoices / payments / exact-decimal allocations
                ├── Dashboard / collection priorities / promises / audit records
                ├── Reminder scheduler → persistent reminder event → local demo outbox
                ├── Interest preview and separately approved accrual records
                └── Local scikit-learn model artifact → issuance-time risk predictions
```

The default workspace is one local demo organization. There is no login, authorization, or verified organization isolation; do not expose the service publicly. The existing reconciliation JSON store remains independent from receivables tables. A user may explicitly link an existing reconciliation transaction to a recorded payment; the engine never allocates settlements automatically.

Database initialization is idempotent. `schema_migrations` tracks the current revision; the v2 additive migration upgrades the initial receivables schema. Migrations use SQLAlchemy metadata creation plus explicit additive SQL and do not rewrite the original reconciliation datasets.

Amounts are INR `Decimal` values persisted as `NUMERIC(14,2)`. Outstanding principal is invoice amount less valid settled allocations. Interest is stored separately and never auto-added to invoice principal.

The ML bundle is generated locally by `ml.train`, loaded from the configured local artifact path, and evaluated only on simulated data unless a user provides an authorized historical dataset plus a provenance sidecar. Joblib artifacts are trusted local files; uploaded files are never loaded as model objects.
