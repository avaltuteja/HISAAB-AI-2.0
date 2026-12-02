"""Load only the application's locally trained artifact and build issuance-time features."""
import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path
import joblib
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.db.models import Invoice, Payment, PaymentAllocation

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = Path(os.getenv("HISAAB_MODEL_ARTIFACT", ROOT / "artifacts" / "hisaab_synthetic_model_v2.joblib"))
METRICS_PATH = ARTIFACT.parent / "model_evaluation_v2.json"


@lru_cache(maxsize=1)
def load_bundle(path: str = str(ARTIFACT)):
    artifact = Path(path)
    if not artifact.is_file():
        raise FileNotFoundError("Trained local risk model artifact is not installed")
    # This path must only point at an artifact produced by ml.train; never accept an upload path.
    return joblib.load(artifact)


def load_metadata():
    if not METRICS_PATH.is_file():
        raise FileNotFoundError("Saved model evaluation metadata is unavailable")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _features(session: Session, customer_id: int, amount: float, credit_days: int, issue: date):
    prior = list(session.scalars(select(Invoice).where(
        Invoice.customer_id == customer_id, Invoice.issue_date < issue,
        Invoice.lifecycle_status == "issued").order_by(Invoice.issue_date, Invoice.id)))
    payment_rows = session.execute(select(PaymentAllocation.invoice_id, Payment.amount, Payment.paid_at,
        PaymentAllocation.amount).join(Payment, Payment.id == PaymentAllocation.payment_id).where(
        PaymentAllocation.invoice_id.in_([i.id for i in prior] or [-1]), Payment.status == "settled")).all()
    by_invoice: dict[int, list[tuple]] = {}
    for invoice_id, payment_total, paid_at, allocation_amount in payment_rows:
        by_invoice.setdefault(invoice_id, []).append((paid_at.date(), float(allocation_amount)))
    matured, total_history = [], 0.0
    for old in prior:
        payments = by_invoice.get(old.id, [])
        paid_asof = sum(value for paid_date, value in payments if paid_date <= issue)
        total_history += max(0.0, float(old.amount) - paid_asof)
        if old.due_date < issue:
            paid_by_due = sum(value for paid_date, value in payments if paid_date <= old.due_date)
            late = int(paid_by_due + 0.005 < float(old.amount))
            known_payments = [(d,v) for d,v in payments if d <= issue]
            final_paid = sum(value for _, value in known_payments) + 0.005 >= float(old.amount)
            final_date = max((d for d, _ in known_payments), default=None) if final_paid else None
            delay = min(120, (final_date - old.due_date).days) if final_date else min(120, (issue - old.due_date).days)
            partial_known = sum(value for paid_date,value in payments if paid_date<=issue) + 0.005 < float(old.amount)
            matured.append((late, delay, int(partial_known and len([1 for paid_date,_ in payments if paid_date<=issue])>0)))
    n = len(matured); late_count = sum(x[0] for x in matured)
    first = min((i.issue_date for i in prior), default=issue)
    a = 2 * np.pi * issue.month / 12
    w = 2 * np.pi * issue.weekday() / 7
    x = np.array([[np.log1p(amount), credit_days, np.sin(a), np.cos(a), np.sin(w), np.cos(w),
        late_count / n if n else 0.0, (late_count + 2)/(n + 4), np.mean([m[1] for m in matured]) if n else 0.0,
        len(prior), late_count, total_history, sum(m[2] for m in matured)/n if n else 0.0,
        (issue - first).days if prior else 0, int(n > 0)]], dtype=float)
    return x


def predict_for_invoice(session: Session, customer_id: int, amount: float, credit_days: int, issue: date):
    bundle = load_bundle()
    x = _features(session, customer_id, amount, credit_days, issue)
    raw = float(bundle["model"].predict_proba(x)[0, 1])
    probability = float(bundle["calibrator"].predict_proba(np.array([[np.log(np.clip(raw, 1e-6, 1-1e-6)/(1-np.clip(raw,1e-6,1-1e-6)))]]))[0, 1])
    median = np.asarray(bundle["feature_medians"], dtype=float)
    factors = []
    for idx, name in enumerate(bundle["feature_names"]):
        altered = x.copy(); altered[0, idx] = median[idx]
        changed_raw = float(bundle["model"].predict_proba(altered)[0, 1])
        changed = float(bundle["calibrator"].predict_proba(np.array([[np.log(np.clip(changed_raw,1e-6,1-1e-6)/(1-np.clip(changed_raw,1e-6,1-1e-6)))]]))[0, 1])
        factors.append({"feature": name, "value": float(x[0, idx]), "reference_value": float(median[idx]), "probability_delta_vs_reference": round(probability-changed, 6)})
    factors.sort(key=lambda item: abs(item["probability_delta_vs_reference"]), reverse=True)
    cat = "high" if probability >= 0.70 else ("medium" if probability >= 0.40 else "low")
    return {"probability_late": round(probability, 6), "risk_category": cat,
        "model_version": bundle["version"], "dataset_kind": bundle["dataset_kind"],
        "explanation_method": "One-feature-at-a-time model sensitivity against training medians; descriptive, not causal.",
        "factors": factors[:5], "feature_values": x[0].tolist()}
