"""Leakage-aware CPU model comparison and chronological evaluation for invoice risk."""
import argparse
import csv
import hashlib
import json
import math
from datetime import date
from pathlib import Path
import joblib
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
    confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score, roc_curve,
    precision_recall_curve)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = ["log_amount_inr", "credit_days", "invoice_month_sin", "invoice_month_cos",
    "invoice_weekday_sin", "invoice_weekday_cos", "historical_late_rate",
    "smoothed_late_rate", "historical_average_delay_days", "previous_invoice_count",
    "previous_overdue_count", "historical_outstanding_inr", "partial_payment_frequency",
    "relationship_days", "customer_history_available"]


def _paid_amount_asof(row: dict, asof: date) -> float:
    amount = 0.0
    first_date = row.get("first_payment_date", "")
    first_amount = float(row.get("first_payment_amount") or 0)
    if first_date and date.fromisoformat(first_date) <= asof:
        amount += first_amount
    paid_date = row.get("paid_date", "")
    if paid_date and date.fromisoformat(paid_date) <= asof and row.get("payment_outcome") != "unpaid":
        amount = float(row["amount_inr"])
    return min(float(row["amount_inr"]), amount)


def build_feature_matrix(rows: list[dict]) -> tuple[np.ndarray, np.ndarray, list[str], list[dict]]:
    """Build issuance-time features. Outcomes enter history only after their due date."""
    by_customer: dict[str, list[dict]] = {}
    output, labels, dates, contexts = [], [], [], []
    ordered = sorted(rows, key=lambda r: (r["issue_date"], r["customer_id"], r["invoice_id"]))
    for row in ordered:
        issue = date.fromisoformat(row["issue_date"])
        prior = [r for r in by_customer.get(row["customer_id"], []) if date.fromisoformat(r["issue_date"]) < issue]
        matured = [r for r in prior if date.fromisoformat(r["due_date"]) < issue]
        matured_late = [int(r["late"]) for r in matured]
        late_count = sum(matured_late)
        delays = []
        for old in matured:
            paid = old.get("paid_date")
            due = date.fromisoformat(old["due_date"])
            # A payment delay is observed only once the full payment date has passed.
            delays.append(min(120, (date.fromisoformat(paid) - due).days) if paid and date.fromisoformat(paid) <= issue else min(120, (issue - due).days))
        first = date.fromisoformat(prior[0]["issue_date"]) if prior else issue
        month_angle = 2 * math.pi * issue.month / 12
        day_angle = 2 * math.pi * issue.weekday() / 7
        historical_outstanding = sum(max(0.0, float(old["amount_inr"]) - _paid_amount_asof(old, issue)) for old in prior)
        partial_count = sum(int(old.get("partial_payment", 0)) for old in matured
            if old.get("first_payment_date") and date.fromisoformat(old["first_payment_date"]) <= issue)
        denominator = len(matured)
        rate = late_count / denominator if denominator else 0.0
        output.append([
            math.log1p(float(row["amount_inr"])), int(row["credit_days"]), math.sin(month_angle), math.cos(month_angle),
            math.sin(day_angle), math.cos(day_angle), rate,
            (late_count + 2.0) / (denominator + 4.0), float(np.mean(delays)) if delays else 0.0,
            len(prior), late_count, historical_outstanding,
            partial_count / denominator if denominator else 0.0,
            (issue - first).days if prior else 0, int(bool(matured)),
        ])
        labels.append(int(row["late"])); dates.append(row["issue_date"])
        contexts.append({"customer_id": row["customer_id"], "history_available": bool(matured), "row": row})
        by_customer.setdefault(row["customer_id"], []).append(row)
    return np.asarray(output, dtype=float), np.asarray(labels, dtype=int), dates, contexts


def _metrics(y, p, threshold=0.5):
    pred = (p >= threshold).astype(int)
    matrix = confusion_matrix(y, pred, labels=[0, 1]).tolist()
    return {"accuracy": float(accuracy_score(y, pred)), "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)), "f1": float(f1_score(y, pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, p)) if len(np.unique(y)) == 2 else None,
        "pr_auc": float(average_precision_score(y, p)), "brier_score": float(brier_score_loss(y, p)),
        "threshold": threshold, "confusion_matrix_labels": ["on_time", "late"], "confusion_matrix": matrix}


def _subset_metrics(y, p, mask):
    return _metrics(y[mask], p[mask]) if int(mask.sum()) and len(np.unique(y[mask])) == 2 else None


def train(data_path: Path, output_dir: Path) -> dict:
    with data_path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    kinds={r.get("dataset_kind","") for r in rows}
    if not rows or len(kinds)!=1 or not (next(iter(kinds)).startswith("synthetic_simulated") or next(iter(kinds))=="user_supplied_historical_claimed"):
        raise ValueError("Training accepts the labeled synthetic fixture or canonical user-supplied historical data")
    dataset_kind=next(iter(kinds))
    if dataset_kind=="user_supplied_historical_claimed":
        manifest_path=data_path.with_suffix(data_path.suffix+".provenance.json")
        if not manifest_path.is_file():raise ValueError("Historical CSV requires its provenance/authorization sidecar")
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("verification_status")!="user_attested_not_independently_verified" or not manifest.get("authorization_attestation"):
            raise ValueError("Historical CSV authorization attestation is missing or invalid")
    else:
        manifest={"dataset_kind":dataset_kind,"source":"ml.generate_data.py","seed":rows[0]["invoice_id"].split("-")[1],"verification_status":"generated synthetic fixture"}
    required = {"invoice_id", "customer_id", "issue_date", "due_date", "amount_inr", "credit_days", "paid_date", "late"}
    if not required.issubset(rows[0]):
        raise ValueError(f"Missing required columns: {sorted(required - set(rows[0]))}")
    X, y, dates_s, contexts = build_feature_matrix(rows)
    issue_dates = sorted({date.fromisoformat(x) for x in dates_s})
    val_start = issue_dates[int(len(issue_dates) * 0.60)]
    test_start = issue_dates[int(len(issue_dates) * 0.80)]
    due = np.array([date.fromisoformat(r["due_date"]) for r in sorted(rows, key=lambda r:(r["issue_date"],r["customer_id"],r["invoice_id"]))], dtype=object)
    issue = np.array([date.fromisoformat(x) for x in dates_s], dtype=object)
    # At each simulated fit cutoff, only labels whose due date has passed are observable.
    tr = (issue < val_start) & (due < val_start)
    va = (issue >= val_start) & (issue < test_start) & (due < test_start)
    te = (issue >= test_start) & (due <= max(due))
    if min(int(tr.sum()), int(va.sum()), int(te.sum())) < 50 or any(len(np.unique(y[m])) < 2 for m in (tr, va, te)):
        raise ValueError("Chronological split lacks enough mature examples of both target classes")
    candidates = {
        "logistic_regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=700, class_weight="balanced", random_state=21)),
        "random_forest": make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(n_estimators=100, max_depth=10, min_samples_leaf=5, max_features="sqrt", n_jobs=2, class_weight="balanced_subsample", random_state=21)),
        "hist_gradient_boosting": make_pipeline(SimpleImputer(strategy="median"), HistGradientBoostingClassifier(max_iter=120, max_leaf_nodes=15, l2_regularization=2.0, learning_rate=0.08, random_state=21)),
    }
    fitted, comparisons = {}, {}
    global_rate = float(y[tr].mean())
    comparisons["global_late_rate_baseline"] = {"validation": _metrics(y[va], np.full(int(va.sum()), global_rate)), "kind": "baseline"}
    cust_rate = np.array([float(X[i, 7]) if X[i, 14] else global_rate for i in range(len(y))])
    comparisons["customer_historical_late_rate_baseline"] = {"validation": _metrics(y[va], cust_rate[va]), "kind": "baseline"}
    for name, model in candidates.items():
        model.fit(X[tr], y[tr]); p = model.predict_proba(X[va])[:, 1]
        fitted[name] = model
        comparisons[name] = {"validation": _metrics(y[va], p), "kind": "model"}
    # Prefer the interpretable logistic model when within 0.01 validation Brier of the best.
    model_names = list(candidates)
    best_name = min(model_names, key=lambda n: comparisons[n]["validation"]["brier_score"])
    best_brier = comparisons[best_name]["validation"]["brier_score"]
    selected = "logistic_regression" if comparisons["logistic_regression"]["validation"]["brier_score"] <= best_brier + 0.01 else best_name
    model = fitted[selected]
    val_p = np.clip(model.predict_proba(X[va])[:, 1], 1e-6, 1 - 1e-6)
    # Validation-only Platt scaling; the test set is not used for calibration/selection.
    val_logits = np.log(val_p / (1 - val_p)).reshape(-1, 1)
    calibrator = LogisticRegression(max_iter=500).fit(val_logits, y[va])
    test_p0 = np.clip(model.predict_proba(X[te])[:, 1], 1e-6, 1 - 1e-6)
    test_p = calibrator.predict_proba(np.log(test_p0 / (1 - test_p0)).reshape(-1, 1))[:, 1]
    uncalibrated_metrics = _metrics(y[te], test_p0)
    metrics = _metrics(y[te], test_p)
    fpr,tpr,_=roc_curve(y[te],test_p);precision_curve,recall_curve,_=precision_recall_curve(y[te],test_p)
    frac, mean_pred = calibration_curve(y[te], test_p, n_bins=10, strategy="quantile")
    returning = np.array([c["history_available"] for c in contexts])[te]
    # The synthetic timeline includes no naturally unseen customers in its final period;
    # also evaluate a clearly labeled cold-start scenario by masking all customer-history features.
    cold_x=X[te].copy(); cold_x[:,6:]=0; cold_x[:,7]=0.5
    cold_raw=np.clip(model.predict_proba(cold_x)[:,1],1e-6,1-1e-6)
    cold_p=calibrator.predict_proba(np.log(cold_raw/(1-cold_raw)).reshape(-1,1))[:,1]
    by_segment = {"cold_start_simulated_masked_history": _metrics(y[te], cold_p), "naturally_cold_start_test_rows": int((~returning).sum()),
        "returning_customer": _subset_metrics(y[te], test_p, returning)}
    metrics.update({"uncalibrated": uncalibrated_metrics, **by_segment,
        "calibration_curve": {"mean_predicted": mean_pred.tolist(), "fraction_positive": frac.tolist()},
        "roc_curve": {"false_positive_rate":fpr.tolist(),"true_positive_rate":tpr.tolist()},
        "precision_recall_curve":{"precision":precision_curve.tolist(),"recall":recall_curve.tolist()},
        "calibration_method": "validation-only sigmoid (Platt scaling)"})
    # Actual held-out one-feature permutation importance is saved; no causal interpretation implied.
    from sklearn.inspection import permutation_importance
    val_imp = permutation_importance(model, X[va], y[va], n_repeats=3, random_state=21, scoring="roc_auc", n_jobs=2)
    importance = sorted([{"feature": FEATURES[i], "mean_auc_decrease": float(val_imp.importances_mean[i]), "std": float(val_imp.importances_std[i])} for i in range(len(FEATURES))], key=lambda z:z["mean_auc_decrease"], reverse=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    model_bundle = {"model": model, "calibrator": calibrator, "feature_names": FEATURES, "feature_medians": np.nanmedian(X[tr], axis=0),
        "version": "hisaab-risk-compare-v2", "selected_model": selected, "dataset_kind": dataset_kind}
    joblib.dump(model_bundle, output_dir / "hisaab_synthetic_model_v2.joblib", compress=3)
    metadata = {"version": model_bundle["version"], "selected_model": selected, "dataset_kind": dataset_kind,
        "dataset_path": str(data_path), "dataset_sha256":hashlib.sha256(data_path.read_bytes()).hexdigest(),"dataset_provenance":manifest,
        "row_count": len(rows), "feature_count": len(FEATURES), "features": FEATURES,
        "training_issue_end": max(issue[tr]).isoformat(), "validation_issue_range": [min(issue[va]).isoformat(), max(issue[va]).isoformat()],
        "test_issue_range": [min(issue[te]).isoformat(), max(issue[te]).isoformat()], "training_labels_observable_before": val_start.isoformat(),
        "validation_labels_observable_before": test_start.isoformat(), "test_rows": int(te.sum()), "train_rows": int(tr.sum()), "validation_rows": int(va.sum()),
        "comparison": comparisons, "test_metrics": metrics, "validation_permutation_importance": importance,
        "limitations": ["Synthetic-only; no real-world performance claim", "Test period remained untouched during model selection and calibration", "Permutation importance describes validation-set predictive sensitivity, not causality"]}
    (output_dir / "model_evaluation_v2.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (output_dir / "model_card_v2.json").write_text(json.dumps({"name":"HISAAB AI invoice payment risk predictor", "version":model_bundle["version"],
        "target":"fully paid by due date (0) vs not fully paid by due date (1)", "prediction_time":"invoice issuance", "dataset_provenance":metadata["dataset_kind"],
        "methods_compared":list(comparisons), "selected_model":selected, "calibration":metrics["calibration_method"],
        "intended_use":"academic demonstration and collection prioritization only; not credit underwriting", "known_limitations":metadata["limitations"]}, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"selected_model":selected,"comparison":comparisons,"test_metrics":metrics,"rows":{"train":int(tr.sum()),"validation":int(va.sum()),"test":int(te.sum())}},indent=2))
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data/ml/synthetic_invoices_v2.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args(); train(args.data, args.output_dir)
