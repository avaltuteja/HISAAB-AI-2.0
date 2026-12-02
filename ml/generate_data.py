"""Generate explicitly synthetic invoice histories; no real business data is used."""
import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

CUSTOMERS = 500
INVOICES = 15_000
START = date(2024, 1, 1)


def generate(seed: int = 20261125) -> list[dict]:
    rng = random.Random(seed)
    # Latent reliability is intentionally noisy and distributions overlap.
    reliability = [rng.betavariate(3.0, 2.5) for _ in range(CUSTOMERS)]
    shifts = [0.0] * CUSTOMERS
    rows = []
    for idx in range(INVOICES):
        customer = idx % CUSTOMERS
        month_index = (idx // CUSTOMERS) % 24
        issue = START + timedelta(days=month_index * 30 + rng.randrange(0, 27))
        amount = round(math.exp(rng.uniform(math.log(2500), math.log(450000))), 2)
        credit_days = rng.choice([7, 15, 30, 30, 45, 60])
        due = issue + timedelta(days=credit_days)
        # Liquidity stress has seasonal and random components, then drifts by customer.
        seasonal_stress = 0.20 if issue.month in (3, 4, 10, 11) else (-0.08 if issue.month in (1, 8) else 0)
        if rng.random() < 0.07:
            shifts[customer] = max(-0.35, min(0.45, shifts[customer] + rng.uniform(-0.22, 0.28)))
        else:
            shifts[customer] *= 0.93
        liquidity_shock = rng.gauss(0, 0.42)
        late_logit = (0.45 - reliability[customer]) * 3.0 + seasonal_stress + shifts[customer] + liquidity_shock
        late_probability = 1 / (1 + math.exp(-late_logit))
        is_paid = rng.random() > max(0.025, min(0.24, 0.035 + (0.18 - reliability[customer]) * 0.20 + max(0, shifts[customer]) * 0.12))
        partial = is_paid and rng.random() < 0.20
        paid_days_after_due = 0
        first_paid_days = None
        if is_paid:
            if rng.random() < late_probability:
                paid_days_after_due = max(1, min(120, int(rng.lognormvariate(2.55, 0.75))))
            else:
                paid_days_after_due = -rng.choices([0, 1, 3, 7], [0.10, 0.25, 0.40, 0.25])[0]
            first_paid_days = paid_days_after_due - (rng.randint(2, 20) if partial else 0)
        paid_date = due + timedelta(days=paid_days_after_due) if is_paid else None
        first_payment_date = due + timedelta(days=first_paid_days) if first_paid_days is not None else None
        first_payment_amount = round(amount * rng.uniform(0.12, 0.68), 2) if partial else (amount if is_paid else 0.0)
        # Target is derived from the generated payment outcome, never from the feature formula.
        late = int((not is_paid) or paid_date > due)
        rows.append({
            "invoice_id": f"SYN-{seed}-{idx+1:05d}", "customer_id": f"C{customer+1:04d}",
            "issue_date": issue.isoformat(), "due_date": due.isoformat(), "amount_inr": f"{amount:.2f}",
            "credit_days": credit_days, "first_payment_date": first_payment_date.isoformat() if first_payment_date else "",
            "first_payment_amount": f"{first_payment_amount:.2f}", "partial_payment": int(partial),
            "paid_date": paid_date.isoformat() if paid_date else "", "payment_outcome": "unpaid" if not is_paid else ("partial_then_paid" if partial else "paid"),
            "late_days": "" if not is_paid else max(0, paid_days_after_due), "late": late,
            "dataset_kind": "synthetic_simulated_not_real_customer_data",
        })
    return sorted(rows, key=lambda r: (r["issue_date"], r["customer_id"], r["invoice_id"]))


def write_dataset(output: Path, seed: int = 20261125) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = generate(seed)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Generated {len(rows)} explicitly synthetic invoices at {output} (seed={seed})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/ml/synthetic_invoices_v2.csv"))
    parser.add_argument("--seed", type=int, default=20261125)
    args = parser.parse_args()
    write_dataset(args.output, args.seed)
