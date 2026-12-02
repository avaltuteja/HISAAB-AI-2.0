"""Reproducible, explicitly synthetic operational fixtures; never clears user records."""
import random
from datetime import date, datetime, timedelta
from decimal import Decimal
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from backend.db.models import (AuditLog, Customer, EmailOutbox, InterestAccrualRecord, Invoice,
    Organization, Payment, PaymentAllocation, PromiseToPay, ReminderEvent, RiskPrediction)
from backend.db.ledger import allocate_payment
from backend.receivables import _org, _maybe_predict, run_reminder_scheduler


def seed_demo(db: Session, *, reset_demo: bool = False) -> dict:
    org=_org(db)
    if not org.demo_workspace: raise ValueError("Demo seed is restricted to the designated demo workspace")
    existing=db.scalar(select(Customer.id).where(Customer.organization_id==org.id,Customer.external_ref=="DEMO-C001"))
    if existing and not reset_demo:
        customers=db.scalar(select(__import__('sqlalchemy').func.count(Customer.id)).where(Customer.organization_id==org.id,Customer.external_ref.like("DEMO-C%"))) or 0
        invoices=db.scalar(select(__import__('sqlalchemy').func.count(Invoice.id)).where(Invoice.organization_id==org.id,Invoice.invoice_number.like("DEMO-%"))) or 0
        return {"status":"already_seeded","customers":customers,"invoices":invoices,"note":"No existing rows were changed."}
    if reset_demo and existing:
        demo_invoices=list(db.scalars(select(Invoice.id).where(Invoice.organization_id==org.id,Invoice.invoice_number.like("DEMO-%"))))
        demo_customers=list(db.scalars(select(Customer.id).where(Customer.organization_id==org.id,Customer.external_ref.like("DEMO-C%"))))
        db.execute(delete(EmailOutbox).where(EmailOutbox.organization_id==org.id,EmailOutbox.reminder_event_id.in_(select(ReminderEvent.id).where(ReminderEvent.invoice_id.in_(demo_invoices)))))
        db.execute(delete(ReminderEvent).where(ReminderEvent.invoice_id.in_(demo_invoices)))
        db.execute(delete(RiskPrediction).where(RiskPrediction.invoice_id.in_(demo_invoices)))
        db.execute(delete(PromiseToPay).where(PromiseToPay.invoice_id.in_(demo_invoices)))
        db.execute(delete(InterestAccrualRecord).where(InterestAccrualRecord.invoice_id.in_(demo_invoices)))
        db.execute(delete(PaymentAllocation).where(PaymentAllocation.invoice_id.in_(demo_invoices)))
        db.execute(delete(Payment).where(Payment.customer_id.in_(demo_customers)))
        db.execute(delete(Invoice).where(Invoice.id.in_(demo_invoices)))
        db.execute(delete(AuditLog).where(AuditLog.organization_id==org.id,AuditLog.entity_id.in_([str(i) for i in demo_invoices+demo_customers])))
        db.execute(delete(Customer).where(Customer.id.in_(demo_customers)))
        db.flush()
    rng=random.Random(20261125); today=date.today(); customers=[]
    business_words=["Aster","Kaveri","Meridian","Summit","Indus","Saffron","Bluepine","Orbit","Cedar","Mosaic"]
    sectors=["Wholesale","Distributors","Manufacturing","Industrial Supplies","Trading"]
    for i in range(50):
        c=Customer(organization_id=org.id,external_ref=f"DEMO-C{i+1:03d}",name=f"{business_words[i%len(business_words)]} {i+1:02d}",
            company_name=f"{business_words[i%len(business_words)]} {sectors[i%len(sectors)]} (Synthetic)",
            email=f"accounts+c{i+1:03d}@example.invalid",phone=None,gstin=None,billing_address=f"Demo industrial estate, Pune, Maharashtra",
            credit_days=[15,30,45,60][i%4],credit_limit=Decimal(str(500000+(i%5)*250000)),notes="Synthetic presentation record; no real business or contact data.")
        db.add(c);customers.append(c)
    db.flush()
    invoices=[]; payment_no=0
    # Eight scenarios repeated 30 times: paid, partial, overdue, late paid, due soon, upcoming, disputed, and higher modeled risk.
    for i in range(240):
        c=customers[i%50];scenario=i%8
        issue_delta,due_delta={0:(-110,-80),1:(-95,-65),2:(-85,-55),3:(-115,-85),4:(-25,5),5:(-12,18),6:(-70,-40),7:(-8,32)}[scenario]
        issue=today+timedelta(days=issue_delta);due=today+timedelta(days=due_delta)
        amount=Decimal(rng.randrange(8000,260000)).quantize(Decimal("0.01"))
        inv=Invoice(organization_id=org.id,customer_id=c.id,invoice_number=f"DEMO-INV-{i+1:04d}",amount=amount,
            issue_date=issue,due_date=due,lifecycle_status="issued",payment_status="unpaid",overdue_status="current",
            dispute_status="open" if scenario==6 else "none",description=f"Synthetic {['packaging materials','industrial supplies','wholesale goods','service charges'][i%4]}",
            notes="Synthetic demo fixture")
        db.add(inv);invoices.append((inv,scenario))
    db.flush()
    for inv,scenario in invoices:
        if scenario in (0,3):
            payment_no+=1;paid=inv.due_date-timedelta(days=2) if scenario==0 else inv.due_date+timedelta(days=10)
            pay=Payment(organization_id=org.id,customer_id=inv.customer_id,external_ref=f"DEMO-PAY-{payment_no:04d}",amount=inv.amount,
                paid_at=datetime.combine(paid,datetime.min.time()),status="settled",method=["bank_transfer","upi","neft"][payment_no%3],notes="Synthetic demo payment")
            db.add(pay);db.flush();allocate_payment(db,payment_id=pay.id,invoice_id=inv.id,amount=inv.amount);inv.payment_status="paid"
        elif scenario==1:
            payment_no+=1;part=(inv.amount*Decimal("0.35")).quantize(Decimal("0.01"))
            pay=Payment(organization_id=org.id,customer_id=inv.customer_id,external_ref=f"DEMO-PAY-{payment_no:04d}",amount=part,
                paid_at=datetime.combine(inv.due_date+timedelta(days=5),datetime.min.time()),status="settled",method="bank_transfer",notes="Synthetic partial payment")
            db.add(pay);db.flush();allocate_payment(db,payment_id=pay.id,invoice_id=inv.id,amount=part);inv.payment_status="partial"
    db.flush()
    # Snapshot issuance-time model predictions for active and paid demo invoices alike.
    for inv,_scenario in invoices:
        try:_maybe_predict(db,org,inv)
        except FileNotFoundError:break
    open_invoices=[inv for inv,sc in invoices if sc in (1,2,4,5,6,7)]
    for i,inv in enumerate(open_invoices[:40]):
        status="broken" if i%5==0 else "open"
        promised=today-timedelta(days=3) if status=="broken" else today+timedelta(days=3+(i%5))
        amt=min(outstanding_for_demo(db,inv),Decimal(rng.randrange(3000,25000))).quantize(Decimal("0.01"))
        db.add(PromiseToPay(organization_id=org.id,invoice_id=inv.id,promised_amount=amt,promised_date=promised,status=status,
            notes="Synthetic customer commitment for demonstration."))
    db.commit()
    reminders=run_reminder_scheduler(db,as_of=today)
    return {"status":"seeded","workspace":org.name,"customers":50,"invoices":240,"payments":payment_no,
        "promises":min(40,len(open_invoices)),"reminder_scheduler":reminders,"dataset_kind":"synthetic_operational_demo_data"}


def outstanding_for_demo(db,inv):
    return inv.amount-sum((a.amount for a in inv.allocations if a.payment and a.payment.status=="settled"),Decimal(0))
