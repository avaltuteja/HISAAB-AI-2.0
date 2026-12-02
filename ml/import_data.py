"""Validate user-supplied historical invoice CSVs and derive only mature, verified outcomes."""
import argparse
import csv
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED={"invoice_id","customer_id","issue_date","due_date","amount_inr","payment_status"}


def import_csv(source:Path,output:Path,*,observation_date:date,provenance:str,authorization:str):
    if not provenance.strip() or not authorization.strip():
        raise ValueError("Provide dataset provenance and an authorization/license attestation; these are recorded, not independently verified.")
    source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    with source.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        missing=REQUIRED-set(reader.fieldnames or [])
        if missing:raise ValueError(f"CSV missing required columns: {sorted(missing)}")
        rows=list(reader)
    output_rows=[];errors=[];seen=set()
    for line,row in enumerate(rows,2):
        try:
            invoice_id=row["invoice_id"].strip();customer=row["customer_id"].strip()
            if not invoice_id or not customer:raise ValueError("invoice_id and customer_id are required")
            if invoice_id in seen:raise ValueError("duplicate invoice_id")
            seen.add(invoice_id)
            issue=date.fromisoformat(row["issue_date"]);due=date.fromisoformat(row["due_date"])
            amount=Decimal(row["amount_inr"]).quantize(Decimal("0.01"))
            if amount<=0:raise ValueError("amount must be positive")
            if due<issue:raise ValueError("due_date precedes issue_date")
            if due>observation_date:continue  # Label not yet observable; exclude, don't infer.
            status=row["payment_status"].strip().lower()
            paid=row.get("paid_date","").strip(); first=row.get("first_payment_date","").strip()
            paid_date=date.fromisoformat(paid) if paid else None
            first_date=date.fromisoformat(first) if first else None
            if status not in {"paid","partial","unpaid"}:raise ValueError("payment_status must be paid, partial, or unpaid")
            if status=="paid" and not paid_date:raise ValueError("paid invoice requires paid_date")
            first_amount=Decimal(row.get("first_payment_amount") or (str(amount) if status=="paid" else "0")).quantize(Decimal("0.01"))
            late=int(status!="paid" or paid_date>due)
            delay=max(0,(paid_date-due).days) if paid_date else ""
            output_rows.append({"invoice_id":invoice_id,"customer_id":customer,"issue_date":issue.isoformat(),"due_date":due.isoformat(),
                "amount_inr":f"{amount:.2f}","credit_days":(due-issue).days,"first_payment_date":first_date.isoformat() if first_date else "",
                "first_payment_amount":f"{first_amount:.2f}","partial_payment":int(status=="partial" or (first_amount>0 and first_amount<amount)),
                "paid_date":paid_date.isoformat() if paid_date else "","payment_outcome":status,"late_days":delay,"late":late,
                "dataset_kind":"user_supplied_historical_claimed"})
        except (ValueError,InvalidOperation,KeyError) as exc:errors.append({"row":line,"error":str(exc)})
    if not output_rows:raise ValueError("No rows with outcomes observable by the chosen observation date")
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=output_rows[0].keys());writer.writeheader();writer.writerows(output_rows)
    manifest={"dataset_kind":"user_supplied_historical_claimed","source_filename":source.name,"source_sha256":source_hash,
        "rows_accepted":len(output_rows),"rows_rejected":len(errors),"observation_date":observation_date.isoformat(),
        "provenance_attestation":provenance,"authorization_attestation":authorization,
        "verification_status":"user_attested_not_independently_verified","target":"not fully paid by due date",
        "excluded_unmatured_rows":len(rows)-len(output_rows)-len(errors),"errors":errors[:100]}
    output.with_suffix(output.suffix+".provenance.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    return manifest


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--observation-date",type=date.fromisoformat,required=True);p.add_argument("--provenance",required=True);p.add_argument("--authorization",required=True)
    a=p.parse_args();print(json.dumps(import_csv(a.source,a.output,observation_date=a.observation_date,provenance=a.provenance,authorization=a.authorization),indent=2))
