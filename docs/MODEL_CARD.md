# Invoice payment risk model card

## Model and target

- Selected estimator: scikit-learn Logistic Regression with median imputation and standardization.
- Target: `0` if fully settled on or before due date; `1` if not fully settled by due date.
- Prediction timestamp: invoice issuance. Past customer outcomes enter features only after their due dates have been observed. Partial-payment frequency and outstanding principal use payment records dated no later than prediction time.
- Features (15): log invoice amount, credit period, issuance month/weekday cyclic encodings, customer historical late rate, beta-smoothed late rate, observable average delay, prior invoice count, prior overdue count, historical outstanding, observed partial-payment frequency, relationship duration, and history availability.
- Model output is a late-payment probability; existing reconciliation confidence remains a separate heuristic score.

## Training and validation

The committed demo dataset is generated locally with seed `20261125`: 15,000 synthetic invoices, 500 synthetic customer IDs, spanning approximately 24 months. Customer reliability, liquidity shocks, seasonal variation and behaviour changes are simulated. Payment outcomes are sampled first; labels are then derived from whether full payment happened by due date. This is not historical company or customer data.

Rows are split chronologically into training, validation and test periods. Training invoices must have due dates before the validation cutoff; validation labels must mature before the test cutoff. Feature preprocessing is fitted only on training rows. Model selection and Platt sigmoid calibration use validation only. Test rows are excluded from model selection and calibration. The test period contains 2,398 invoices; it naturally contains no cold-start customers, so a separate synthetic test scenario masks customer-history features and is labeled as such.

## Current test results

Measured on the saved synthetic test period after validation-only sigmoid calibration:

| Metric | Result |
|---|---:|
| Accuracy | 0.582 |
| Precision | 0.579 |
| Recall | 0.424 |
| F1 | 0.490 |
| ROC-AUC | 0.611 |
| PR-AUC | 0.572 |
| Brier score | 0.241 |

Cold-start masked-history scenario: ROC-AUC 0.533, Brier 0.250. Returning-customer chronological test: ROC-AUC 0.611, Brier 0.241. This indicates modest ranking signal and limited calibration/predictive strength. These results must not be described as real-world performance.

The tested comparisons are global late-rate baseline, smoothed customer-history baseline, Logistic Regression, Random Forest (100 trees, depth 10) and HistGradientBoosting (120 iterations, 15 leaf nodes). Validation metrics, held-out curves, confusion matrix, calibration curve and permutation importance are saved in `artifacts/model_evaluation_v2.json`.

## Explanations and limitations

Individual invoice explanations change one feature at a time to its training median and report the model probability delta. Validation permutation importance is saved for overall model sensitivity. These values are descriptive, not causal. Synthetic-only evaluation, 500 simulated customers, assumed payment process, and no independent historical validation limit applicability. It is an academic collection-prioritization aid, not a credit bureau score or underwriting decision. A licensed, representative historical B2B dataset and external validation are required before operational reliance.

## Reproducibility

```bash
source .venv/bin/activate
python -m ml.generate_data --output data/ml/synthetic_invoices_v2.csv --seed 20261125
python -m ml.train --data data/ml/synthetic_invoices_v2.csv --output-dir artifacts
```

The model artifact is a trusted local joblib file created by this training command. Do not load user-uploaded serialized models.
