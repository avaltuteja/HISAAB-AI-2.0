"""Local single-organization receivables API; never sends real email."""
import csv
import io
import json
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.db.database import SessionLocal
from backend.db.ledger import AllocationError, allocate_payment, outstanding_balance, refresh_invoice_status
from backend.db.models import (AppSetting, AuditLog, Customer, EmailOutbox, InterestAccrualRecord,
    InterestPolicy, Invoice, ModelVersion, Organization, Payment, PaymentAllocation, PromiseToPay,
    ReconciliationReference, ReminderEvent, ReminderPolicy, RiskPrediction)
from ml.predict import load_bundle, load_metadata, predict_for_invoice
from backend.email_delivery import (effective_recipient, live_delivery_ready, render_html_email,
    send_email, smtp_config, smtp_readiness, test_smtp_connection, valid_email)

router = APIRouter(prefix="/api", tags=["Receivables"])
CENT = Decimal("0.01")
MAX_CSV_BYTES = 2 * 1024 * 1024


def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _org(db: Session) -> Organization:
    row = db.scalar(select(Organization).order_by(Organization.id).limit(1))
    if not row:
        raise HTTPException(503, "Demo organization is not initialized")
    return row


def _today(org: Organization) -> date:
    try: return datetime.now(ZoneInfo(org.timezone)).date()
    except ZoneInfoNotFoundError: return date.today()


def _audit(db, org_id, entity, entity_id, action, details=None):
    db.add(AuditLog(organization_id=org_id, entity_type=entity, entity_id=str(entity_id), action=action,
        details_json=json.dumps(details or {}, default=str, ensure_ascii=False)))


def _cancel_reminders(db:Session,invoice_id:int):
    ids=select(ReminderEvent.id).where(ReminderEvent.invoice_id==invoice_id,ReminderEvent.status.in_(["scheduled","queued","failed"]))
    db.query(ReminderEvent).filter(ReminderEvent.id.in_(ids)).update({ReminderEvent.status:"cancelled"},synchronize_session=False)
    db.query(EmailOutbox).filter(EmailOutbox.reminder_event_id.in_(ids),EmailOutbox.status.in_(["queued","failed"])).update({EmailOutbox.status:"cancelled"},synchronize_session=False)


def _money(value) -> str:
    return str(Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP))


def _outstanding(db: Session, invoice: Invoice) -> Decimal:
    return outstanding_balance(db, invoice.id)


def _invoice_dict(db: Session, invoice: Invoice, include_customer=True):
    bal = _outstanding(db, invoice)
    today = _today(_org(db))
    overdue_days = max(0, (today - invoice.due_date).days) if bal > 0 and invoice.due_date < today else 0
    invoice.overdue_status="overdue" if overdue_days else "current"
    p = db.scalar(select(RiskPrediction).where(RiskPrediction.invoice_id == invoice.id).order_by(RiskPrediction.created_at.desc()).limit(1))
    d = {"id":invoice.id,"customer_id":invoice.customer_id,"invoice_number":invoice.invoice_number,
        "amount":_money(invoice.amount),"currency":invoice.currency,"issue_date":invoice.issue_date.isoformat(),
        "due_date":invoice.due_date.isoformat(),"lifecycle_status":invoice.lifecycle_status,
        "payment_status":invoice.payment_status,"overdue_status":"overdue" if overdue_days else "current",
        "dispute_status":invoice.dispute_status,"outstanding":_money(bal),"overdue_days":overdue_days,
        "description":invoice.description,"notes":invoice.notes,"reconciliation_reference":invoice.reconciliation_reference,
        "risk":({"probability_late":float(p.probability_late),"prediction_id":p.id,"created_at":p.created_at.isoformat(),"model_version_id":p.model_version_id} if p else None)}
    if include_customer:
        c=db.get(Customer,invoice.customer_id); d["customer_name"]=c.name if c else "Unknown"
    return d


class CustomerIn(BaseModel):
    external_ref: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    company_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=30)
    gstin: str | None = Field(default=None, min_length=15, max_length=15)
    billing_address: str | None = None
    credit_days: int = Field(default=30, ge=0, le=365)
    credit_limit: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    notes: str | None = None

    @field_validator("email","phone","gstin","company_name","billing_address","notes",mode="before")
    @classmethod
    def blank_optional_to_none(cls,value):
        return None if isinstance(value,str) and not value.strip() else value


class InvoiceIn(BaseModel):
    customer_id: int
    invoice_number: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    issue_date: date = Field(default_factory=date.today)
    due_date: date | None = None
    credit_days: int | None = Field(default=None, ge=0, le=365)
    lifecycle_status: str = Field(default="issued", pattern="^(draft|issued)$")
    description: str | None = None
    notes: str | None = None


class PaymentIn(BaseModel):
    customer_id: int
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    paid_at: datetime
    external_ref: str | None = Field(default=None, max_length=120)
    method: str = Field(default="bank_transfer", max_length=40)
    notes: str | None = None
    allocations: list[dict] = Field(min_length=1, max_length=30)


class PromiseIn(BaseModel):
    invoice_id: int
    promised_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    promised_date: date
    notes: str | None = None


class InterestPolicyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    annual_rate_percent: Decimal = Field(gt=0, le=100, max_digits=7, decimal_places=4)
    grace_days: int = Field(default=0, ge=0, le=365)
    effective_date: date
    contractual_terms_confirmed: bool = False


class InterestApproval(BaseModel):
    invoice_id: int
    policy_id: int
    approved: bool = False
    note: str = Field(min_length=3, max_length=1000)


class ReminderPolicyIn(BaseModel):
    name: str = Field(min_length=1,max_length=120)
    days_from_due: int = Field(ge=-30,le=365)
    template_subject: str = Field(min_length=1,max_length=250)
    template_body: str = Field(min_length=1,max_length=10000)
    active: bool = True


class NoteIn(BaseModel):
    note: str = Field(min_length=1,max_length=2000)


class LiveEmailToggle(BaseModel):
    enabled: bool
    confirmed: bool = False


class TestEmailRequest(BaseModel):
    confirm_send: bool = False


class SendReminderNowRequest(BaseModel):
    confirm_send: bool = False
    confirmed_recipient: str | None = None


class EmailSettingsUpdate(BaseModel):
    payment_instructions: str = Field(min_length=1,max_length=2000)


def _maybe_predict(db, org, invoice):
    if invoice.lifecycle_status != "issued": return None
    customer = db.get(Customer, invoice.customer_id)
    try:
        result = predict_for_invoice(db, customer.id, float(invoice.amount), (invoice.due_date-invoice.issue_date).days,
            invoice.issue_date)
    except FileNotFoundError:
        return None
    version = db.scalar(select(ModelVersion).where(ModelVersion.version == result["model_version"]))
    if not version:
        version = ModelVersion(name="HISAAB synthetic invoice risk model", version=result["model_version"],
            artifact_path="artifacts/hisaab_synthetic_model_v2.joblib", dataset_kind=result["dataset_kind"],
            metrics_json=json.dumps(load_metadata(), default=str))
        db.add(version); db.flush()
    row = RiskPrediction(organization_id=org.id, invoice_id=invoice.id, model_version_id=version.id,
        probability_late=Decimal(str(result["probability_late"])),
        explanation_json=json.dumps({k:v for k,v in result.items() if k not in ("feature_values",)}, default=str))
    db.add(row); db.flush()
    return result


@router.get("/receivables/health")
def receivables_health(db: Session = Depends(db_session)):
    try:
        bundle=load_bundle(); meta=load_metadata()
        return {"status":"healthy","database":"connected","model_available":True,"model_version":bundle["version"],"dataset_kind":meta["dataset_kind"]}
    except (FileNotFoundError, OSError):
        return {"status":"degraded","database":"connected","model_available":False,"detail":"Install a locally trained model artifact"}


@router.get("/dashboard")
def dashboard(db: Session = Depends(db_session)):
    org=_org(db); today=_today(org); invoices=list(db.scalars(select(Invoice).where(Invoice.organization_id==org.id, Invoice.lifecycle_status=="issued")))
    total=Decimal(0); collected=Decimal(0); overdue=Decimal(0); due7=Decimal(0); high=Decimal(0)
    aging={"not_yet_due":Decimal(0),"1_30":Decimal(0),"31_60":Decimal(0),"61_90":Decimal(0),"over_90":Decimal(0)}
    risk_buckets={"high":0,"medium":0,"low":0}; due_by=[]
    for inv in invoices:
        bal=_outstanding(db,inv); total+=inv.amount; collected+=inv.amount-bal
        days=(today-inv.due_date).days
        inv.overdue_status="overdue" if bal>0 and days>0 else "current"
        if bal and days>0:
            overdue+=bal; aging["1_30" if days<=30 else "31_60" if days<=60 else "61_90" if days<=90 else "over_90"]+=bal
        else:
            aging["not_yet_due"]+=bal
            if bal and 0 <= (inv.due_date-today).days <=7: due7+=bal
        prediction=db.scalar(select(RiskPrediction).where(RiskPrediction.invoice_id==inv.id).order_by(RiskPrediction.created_at.desc()).limit(1))
        if prediction and inv.due_date>=today and inv.payment_status!="paid":
            category="high" if prediction.probability_late>=Decimal("0.7") else "medium" if prediction.probability_late>=Decimal("0.4") else "low"
            risk_buckets[category]+=1
            if category=="high": high+=bal
        if bal and today <= inv.due_date <= today+timedelta(days=7):
            due_by.append({"invoice_id":inv.id,"invoice_number":inv.invoice_number,"customer_name":db.get(Customer,inv.customer_id).name,"due_date":inv.due_date.isoformat(),"outstanding":_money(bal)})
    active_customers=db.scalar(select(func.count(Customer.id)).where(Customer.organization_id==org.id,Customer.archived.is_(False))) or 0
    pending=db.scalar(select(func.count(ReminderEvent.id)).where(ReminderEvent.organization_id==org.id,ReminderEvent.status.in_(["scheduled","queued"]))) or 0
    collection_rate=(collected/total*100) if total else Decimal(0)
    # Recompute actual allocated receipts only, avoiding unallocated or reversed amounts.
    monthly_paid={}
    alloc_rows=db.execute(select(Payment.paid_at,PaymentAllocation.amount).join(PaymentAllocation,PaymentAllocation.payment_id==Payment.id).where(Payment.organization_id==org.id,Payment.status=="settled")).all()
    for paid_at,amount in alloc_rows:
        k=paid_at.strftime("%Y-%m"); monthly_paid[k]=monthly_paid.get(k,Decimal(0))+amount
    db.commit()
    return {"organization":{"name":org.name,"timezone":org.timezone,"currency":org.currency,"workspace":"single-organization demo"},
        "as_of":today.isoformat(),"total_receivables":_money(total),"total_outstanding":_money(total-collected),"amount_collected":_money(collected),
        "overdue_amount":_money(overdue),"due_within_7_days":_money(due7),"high_risk_exposure":_money(high),
        "collection_rate":round(float(collection_rate),2),"active_customers":active_customers,"pending_followups":pending,
        "upcoming_reminders":pending,"aging":{k:_money(v) for k,v in aging.items()},"risk_distribution":risk_buckets,
        "monthly_collections":[{"month":k,"amount":_money(v)} for k,v in sorted(monthly_paid.items())],
        "upcoming_due_dates":sorted(due_by,key=lambda x:x["due_date"])[:8],
        "top_outstanding_customers":_top_customers(db,org.id)[:8],"collection_priorities":_collection_rows(db,org,today)[:8]}


def _top_customers(db, org_id):
    sums={}
    for inv in db.scalars(select(Invoice).where(Invoice.organization_id==org_id,Invoice.lifecycle_status=="issued")):
        bal=_outstanding(db,inv)
        if bal: sums[inv.customer_id]=sums.get(inv.customer_id,Decimal(0))+bal
    return [{"customer_id":cid,"name":db.get(Customer,cid).name,"outstanding":_money(bal)} for cid,bal in sorted(sums.items(),key=lambda x:x[1],reverse=True)]


@router.get("/customers")
def list_customers(search: str|None=None, archived: bool=False, page:int=Query(1,ge=1), page_size:int=Query(25,ge=1,le=100), db:Session=Depends(db_session)):
    org=_org(db); q=select(Customer).where(Customer.organization_id==org.id,Customer.archived==archived)
    if search: q=q.where((Customer.name.ilike(f"%{search[:100]}%"))|(Customer.external_ref.ilike(f"%{search[:100]}%"))|(Customer.company_name.ilike(f"%{search[:100]}%")))
    total=db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows=list(db.scalars(q.order_by(Customer.name).offset((page-1)*page_size).limit(page_size)))
    return {"items":[_customer_dict(db,c) for c in rows],"total":total,"page":page,"page_size":page_size}


def _customer_dict(db,c):
    invoices=list(db.scalars(select(Invoice).where(Invoice.customer_id==c.id,Invoice.lifecycle_status=="issued")))
    billed=sum((i.amount for i in invoices),Decimal(0)); out=sum((_outstanding(db,i) for i in invoices),Decimal(0))
    overdue=sum((_outstanding(db,i) for i in invoices if i.due_date<_today(_org(db))),Decimal(0))
    return {"id":c.id,"external_ref":c.external_ref,"name":c.name,"company_name":c.company_name,"email":c.email,
        "phone":c.phone,"gstin":c.gstin,"billing_address":c.billing_address,"credit_days":c.credit_days,
        "credit_limit":_money(c.credit_limit) if c.credit_limit else None,"notes":c.notes,"archived":c.archived,
        "total_invoiced":_money(billed),"outstanding":_money(out),"overdue":_money(overdue)}


@router.post("/customers",status_code=201)
def create_customer(body:CustomerIn,db:Session=Depends(db_session)):
    org=_org(db); c=Customer(organization_id=org.id,**body.model_dump())
    db.add(c)
    try: db.flush(); _audit(db,org.id,"customer",c.id,"created"); db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409,"Customer reference already exists")
    return _customer_dict(db,c)


@router.patch("/customers/{customer_id}")
def update_customer(customer_id:int,body:CustomerIn,db:Session=Depends(db_session)):
    org=_org(db); c=db.get(Customer,customer_id)
    if not c or c.organization_id!=org.id: raise HTTPException(404,"Customer not found")
    for k,v in body.model_dump().items(): setattr(c,k,v)
    _audit(db,org.id,"customer",c.id,"updated"); db.commit(); return _customer_dict(db,c)


@router.post("/customers/{customer_id}/archive")
def archive_customer(customer_id:int,db:Session=Depends(db_session)):
    org=_org(db); c=db.get(Customer,customer_id)
    if not c or c.organization_id!=org.id: raise HTTPException(404,"Customer not found")
    if not c.archived:
        c.archived=True; _audit(db,org.id,"customer",c.id,"archived"); db.commit()
    return {"id":c.id,"archived":c.archived}


@router.get("/customers/{customer_id}")
def customer_detail(customer_id:int,db:Session=Depends(db_session)):
    org=_org(db); c=db.get(Customer,customer_id)
    if not c or c.organization_id!=org.id: raise HTTPException(404,"Customer not found")
    result=_customer_dict(db,c)
    invoices=list(db.scalars(select(Invoice).where(Invoice.customer_id==c.id).order_by(Invoice.issue_date.desc()).limit(100)))
    result["invoices"]=[_invoice_dict(db,i,False) for i in invoices]
    payments=list(db.scalars(select(Payment).where(Payment.customer_id==c.id).order_by(Payment.paid_at.desc()).limit(100)))
    result["payments"]=[{"id":p.id,"amount":_money(p.amount),"paid_at":p.paid_at.isoformat(),"reference":p.external_ref,"status":p.status,"method":p.method} for p in payments]
    result["late_payment_rate"]=_customer_late_rate(db,c.id)
    result["average_payment_delay_days"]=_customer_average_delay(db,c.id)
    result["reliability_indicator"]=("historically consistent" if result["late_payment_rate"] is not None and result["late_payment_rate"]<.2 else "mixed historical behaviour" if result["late_payment_rate"] is not None and result["late_payment_rate"]<.5 else "frequent late payment history" if result["late_payment_rate"] is not None else "limited history")
    result["payment_reliability_note"]="Historical receivables behaviour; not a credit bureau score."
    result["promises"]=[_promise_dict(p) for p in db.scalars(select(PromiseToPay).where(PromiseToPay.invoice_id.in_([i.id for i in invoices] or [-1])).order_by(PromiseToPay.promised_date.desc()))]
    result["reminders"]=[_reminder_dict(e) for e in db.scalars(select(ReminderEvent).where(ReminderEvent.invoice_id.in_([i.id for i in invoices] or [-1])).order_by(ReminderEvent.scheduled_for.desc()).limit(50))]
    return result


def _customer_late_rate(db, customer_id):
    invoices=list(db.scalars(select(Invoice).where(Invoice.customer_id==customer_id,Invoice.lifecycle_status=="issued",Invoice.due_date<date.today())))
    if not invoices:return None
    late=0
    for inv in invoices:
        paid=db.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount),0)).join(Payment,Payment.id==PaymentAllocation.payment_id).where(PaymentAllocation.invoice_id==inv.id,Payment.status=="settled",func.date(Payment.paid_at)<=inv.due_date.isoformat())) or 0
        if Decimal(str(paid))+CENT<inv.amount:late+=1
    return round(late/len(invoices),4)


def _customer_average_delay(db,customer_id):
    invoices=list(db.scalars(select(Invoice).where(Invoice.customer_id==customer_id,Invoice.lifecycle_status=="issued",Invoice.due_date<date.today())))
    delays=[]
    for inv in invoices:
        paid_at=db.scalar(select(func.max(Payment.paid_at)).join(PaymentAllocation,PaymentAllocation.payment_id==Payment.id).where(PaymentAllocation.invoice_id==inv.id,Payment.status=="settled"))
        delays.append(max(0,(paid_at.date()-inv.due_date).days) if paid_at else max(0,(date.today()-inv.due_date).days))
    return round(sum(delays)/len(delays),1) if delays else None


@router.get("/invoices")
def list_invoices(search:str|None=None,status:str|None=None,risk:str|None=None,customer_id:int|None=None,
    sort_by:str=Query("due_date",pattern="^(due_date|issue_date|amount|invoice_number|customer)$"),sort_order:str=Query("asc",pattern="^(asc|desc)$"),
    page:int=Query(1,ge=1),page_size:int=Query(25,ge=1,le=100),db:Session=Depends(db_session)):
    org=_org(db); q=select(Invoice).where(Invoice.organization_id==org.id)
    if customer_id:q=q.where(Invoice.customer_id==customer_id)
    if search:q=q.where(Invoice.invoice_number.ilike(f"%{search[:100]}%"))
    if status=="disputed":q=q.where(Invoice.dispute_status=="open")
    if status in ("draft","issued","cancelled"):q=q.where(Invoice.lifecycle_status==status)
    if status in ("paid","partial","unpaid"):q=q.where(Invoice.payment_status==status)
    if status=="overdue":q=q.where(Invoice.due_date<_today(org),Invoice.payment_status!="paid",Invoice.lifecycle_status=="issued")
    if status=="due_soon":q=q.where(Invoice.due_date>=_today(org),Invoice.due_date<=_today(org)+timedelta(days=7),Invoice.payment_status!="paid")
    total=db.scalar(select(func.count()).select_from(q.subquery())) or 0
    sort_column={"due_date":Invoice.due_date,"issue_date":Invoice.issue_date,"amount":Invoice.amount,"invoice_number":Invoice.invoice_number,"customer":Invoice.customer_id}[sort_by]
    rows=list(db.scalars(q.order_by(sort_column.desc() if sort_order=="desc" else sort_column.asc()).offset((page-1)*page_size).limit(page_size)))
    items=[_invoice_dict(db,i) for i in rows]
    if risk in ("high","medium","low"):
        items=[i for i in items if i["risk"] and ("high" if i["risk"]["probability_late"]>=.7 else "medium" if i["risk"]["probability_late"]>=.4 else "low")==risk]
    return {"items":items,"total":total,"page":page,"page_size":page_size}


@router.post("/invoices",status_code=201)
def create_invoice(body:InvoiceIn,db:Session=Depends(db_session)):
    org=_org(db); cust=db.get(Customer,body.customer_id)
    if not cust or cust.organization_id!=org.id or cust.archived:raise HTTPException(400,"Select an active customer in this workspace")
    issue=body.issue_date; credit=body.credit_days if body.credit_days is not None else cust.credit_days
    due=body.due_date or issue+timedelta(days=credit)
    if due<issue:raise HTTPException(422,"Due date cannot precede invoice issue date")
    inv=Invoice(organization_id=org.id,customer_id=cust.id,invoice_number=body.invoice_number.strip(),amount=body.amount.quantize(CENT),issue_date=issue,due_date=due,
        lifecycle_status=body.lifecycle_status,payment_status="unpaid",overdue_status="current",description=body.description,notes=body.notes)
    db.add(inv)
    try:
        db.flush(); risk=_maybe_predict(db,org,inv); _audit(db,org.id,"invoice",inv.id,"created",{"invoice_number":inv.invoice_number,"risk_version":risk.get("model_version") if risk else None}); db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Invoice number already exists")
    return _invoice_dict(db,inv)


@router.get("/invoices/{invoice_id}")
def invoice_detail(invoice_id:int,db:Session=Depends(db_session)):
    org=_org(db); inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    result=_invoice_dict(db,inv)
    result["payments"]=db.execute(select(Payment,PaymentAllocation.amount).join(PaymentAllocation,PaymentAllocation.payment_id==Payment.id).where(PaymentAllocation.invoice_id==inv.id).order_by(Payment.paid_at)).all()
    result["payments"]=[{"payment_id":p.id,"amount":_money(a),"payment_amount":_money(p.amount),"paid_at":p.paid_at.isoformat(),"reference":p.external_ref,"status":p.status,"method":p.method} for p,a in result["payments"]]
    pred=db.scalar(select(RiskPrediction).where(RiskPrediction.invoice_id==inv.id).order_by(RiskPrediction.created_at.desc()).limit(1))
    result["risk_explanation"]=json.loads(pred.explanation_json) if pred else None
    result["reminders"]=[_reminder_dict(e) for e in db.scalars(select(ReminderEvent).where(ReminderEvent.invoice_id==inv.id).order_by(ReminderEvent.scheduled_for))]
    result["promises"]=[_promise_dict(p) for p in db.scalars(select(PromiseToPay).where(PromiseToPay.invoice_id==inv.id).order_by(PromiseToPay.created_at.desc()))]
    result["interest"]=[{"id":a.id,"amount":_money(a.amount),"principal":_money(a.principal),"status":a.status,"approved":a.approved} for a in db.scalars(select(InterestAccrualRecord).where(InterestAccrualRecord.invoice_id==inv.id))]
    result["audit"]=[{"action":a.action,"created_at":a.created_at.isoformat(),"details":json.loads(a.details_json)} for a in db.scalars(select(AuditLog).where(AuditLog.entity_type=="invoice",AuditLog.entity_id==str(inv.id)).order_by(AuditLog.created_at))]
    return result


@router.post("/invoices/{invoice_id}/notes")
def add_collection_note(invoice_id:int,body:NoteIn,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    _audit(db,org.id,"invoice",inv.id,"collection_note",{"note":body.note})
    if inv.notes:inv.notes=inv.notes+"\n"+body.note
    else:inv.notes=body.note
    db.commit();return {"invoice_id":inv.id,"note_recorded":True}


@router.post("/invoices/{invoice_id}/follow-up")
def reschedule_followup(invoice_id:int,scheduled_for:datetime,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if outstanding_balance(db,inv.id)<=0:raise HTTPException(409,"Paid invoice does not need follow-up")
    e=ReminderEvent(organization_id=org.id,invoice_id=inv.id,policy_id=None,scheduled_for=scheduled_for.replace(tzinfo=None),status="scheduled",channel="demo_outbox")
    db.add(e);db.flush();_audit(db,org.id,"invoice",inv.id,"followup_rescheduled",{"scheduled_for":scheduled_for.isoformat()});db.commit();return _reminder_dict(e)


@router.patch("/invoices/{invoice_id}")
def update_invoice(invoice_id:int,body:InvoiceIn,db:Session=Depends(db_session)):
    org=_org(db); inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if inv.payment_status!="unpaid":raise HTTPException(409,"Invoices with allocations cannot be edited")
    if inv.lifecycle_status=="cancelled":raise HTTPException(409,"Cancelled invoice cannot be edited")
    customer=db.get(Customer,body.customer_id)
    if not customer or customer.organization_id!=org.id or customer.archived:raise HTTPException(400,"Select an active customer in this workspace")
    new_due=body.due_date or body.issue_date+timedelta(days=body.credit_days if body.credit_days is not None else customer.credit_days)
    if inv.lifecycle_status=="issued" and (body.customer_id!=inv.customer_id or body.amount!=inv.amount or body.issue_date!=inv.issue_date or new_due!=inv.due_date):
        raise HTTPException(409,"An issued invoice's customer, amount, issue date and due date are immutable; create a corrected invoice instead")
    was_draft=inv.lifecycle_status=="draft"
    if body.amount < inv.amount and body.amount < inv.amount-outstanding_balance(db,inv.id):raise HTTPException(409,"Cannot reduce below allocated payments")
    for key,val in body.model_dump().items():
        if key=="due_date" and val is None:continue
        setattr(inv,key,val)
    inv.due_date=new_due
    if was_draft and inv.lifecycle_status=="issued":_maybe_predict(db,org,inv)
    _audit(db,org.id,"invoice",inv.id,"updated"); db.commit(); return _invoice_dict(db,inv)


@router.post("/invoices/{invoice_id}/cancel")
def cancel_invoice(invoice_id:int,db:Session=Depends(db_session)):
    org=_org(db); inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if outstanding_balance(db,inv.id)!=inv.amount:raise HTTPException(409,"Only invoices without payments can be cancelled")
    inv.lifecycle_status="cancelled"
    _cancel_reminders(db,inv.id)
    _audit(db,org.id,"invoice",inv.id,"cancelled");db.commit();return {"id":inv.id,"lifecycle_status":inv.lifecycle_status}


def _csv_rows(upload:UploadFile):
    data=upload.file.read(MAX_CSV_BYTES+1)
    if len(data)>MAX_CSV_BYTES:raise HTTPException(413,"CSV exceeds 2 MB limit")
    try: text=data.decode("utf-8-sig"); return list(csv.DictReader(io.StringIO(text)))
    except (UnicodeDecodeError,csv.Error):raise HTTPException(400,"Invalid UTF-8 CSV")


def _validate_invoice_csv(db,org,rows):
    seen=set(); valid=[]; errors=[]
    for number,row in enumerate(rows,2):
        try:
            ref=(row.get("customer_ref") or "").strip(); no=(row.get("invoice_number") or "").strip()
            cust=db.scalar(select(Customer).where(Customer.organization_id==org.id,Customer.external_ref==ref,Customer.archived.is_(False)))
            if not cust:raise ValueError("unknown customer_ref")
            amount=Decimal((row.get("amount") or "").strip()).quantize(CENT)
            if amount<=0:raise ValueError("amount must be positive")
            issue=date.fromisoformat(row["issue_date"]); due=date.fromisoformat(row["due_date"]) if row.get("due_date") else issue+timedelta(days=cust.credit_days)
            if due<issue:raise ValueError("due_date precedes issue_date")
            if not no:raise ValueError("invoice_number required")
            if no in seen or db.scalar(select(Invoice.id).where(Invoice.organization_id==org.id,Invoice.invoice_number==no)):raise ValueError("duplicate invoice_number")
            seen.add(no);valid.append({"customer_id":cust.id,"invoice_number":no,"amount":amount,"issue_date":issue,"due_date":due,"description":row.get("description")})
        except (ValueError,InvalidOperation,KeyError) as e:errors.append({"row":number,"error":str(e)})
    return valid,errors


@router.get("/invoices/import/template.csv")
def invoice_template():
    from fastapi.responses import StreamingResponse
    return StreamingResponse(iter(["customer_ref,invoice_number,amount,issue_date,due_date,description\nCUST-001,INV-1001,12500.00,2026-01-01,2026-01-31,Office supplies\n"]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=hisaab_invoice_template.csv"})


@router.post("/invoices/import/preview")
def invoice_import_preview(file:UploadFile=File(...),db:Session=Depends(db_session)):
    org=_org(db);rows=_csv_rows(file);valid,errors=_validate_invoice_csv(db,org,rows)
    return {"preview_only":True,"valid_rows":len(valid),"invalid_rows":len(errors),"errors":errors,"preview":[{**x,"amount":_money(x["amount"]),"issue_date":x["issue_date"].isoformat(),"due_date":x["due_date"].isoformat()} for x in valid[:10]]}


@router.post("/invoices/import")
def invoice_import(file:UploadFile=File(...),db:Session=Depends(db_session)):
    org=_org(db);rows=_csv_rows(file);valid,errors=_validate_invoice_csv(db,org,rows); created=[]
    for item in valid:
        inv=Invoice(organization_id=org.id,**item);db.add(inv);db.flush();_maybe_predict(db,org,inv);created.append(inv.id);_audit(db,org.id,"invoice",inv.id,"csv_import")
    db.commit();return {"created":len(created),"invoice_ids":created,"rejected":errors,"note":"Valid rows imported; invalid or duplicate rows were skipped."}


@router.post("/payments",status_code=201)
def record_payment(body:PaymentIn,db:Session=Depends(db_session)):
    org=_org(db); ref=(body.external_ref or f"MANUAL-{uuid.uuid4().hex[:14]}").strip()
    if db.scalar(select(Payment.id).where(Payment.organization_id==org.id,Payment.external_ref==ref)):raise HTTPException(409,"Payment reference already exists")
    cust=db.get(Customer,body.customer_id)
    if not cust or cust.organization_id!=org.id:raise HTTPException(400,"Customer not found")
    payment=Payment(organization_id=org.id,customer_id=cust.id,external_ref=ref,amount=body.amount.quantize(CENT),paid_at=body.paid_at,
        method=body.method,status="settled",notes=body.notes);db.add(payment)
    try:
        db.flush();alloc_total=Decimal(0);invoices=[]
        for item in body.allocations:
            try: invoice_id=int(item["invoice_id"]); amount=Decimal(str(item["amount"])).quantize(CENT)
            except Exception:raise HTTPException(422,"Each allocation requires invoice_id and decimal amount")
            inv=db.get(Invoice,invoice_id)
            if not inv or inv.organization_id!=org.id or inv.customer_id!=cust.id:raise HTTPException(400,"Allocation invoice must belong to selected customer")
            allocate_payment(db,payment_id=payment.id,invoice_id=inv.id,amount=amount);alloc_total+=amount;invoices.append(inv)
        if alloc_total>payment.amount:raise HTTPException(422,"Allocations exceed payment amount")
        for inv in invoices:
            refresh_invoice_status(db,inv)
            inv.overdue_status="overdue" if outstanding_balance(db,inv.id)>0 and inv.due_date<_today(org) else "current"
            for promise in db.scalars(select(PromiseToPay).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled"]))) :
                paid_promise=db.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount),0)).join(Payment,Payment.id==PaymentAllocation.payment_id).where(
                    PaymentAllocation.invoice_id==inv.id,Payment.status=="settled",Payment.paid_at>promise.created_at,
                    Payment.paid_at<=datetime.combine(promise.promised_date,time.max))) or 0
                if Decimal(str(paid_promise))>=promise.promised_amount:
                    promise.status="fulfilled";_audit(db,org.id,"promise",promise.id,"fulfilled_from_verified_payment",{"payment_id":payment.id})
            if outstanding_balance(db,inv.id)==0:
                _cancel_reminders(db,inv.id)
            _audit(db,org.id,"invoice",inv.id,"payment_allocated",{"payment_id":payment.id,"amount":str(next(Decimal(str(i["amount"])) for i in body.allocations if int(i["invoice_id"])==inv.id))})
        _audit(db,org.id,"payment",payment.id,"recorded",{"reference":ref,"amount":_money(payment.amount)});db.commit()
    except AllocationError as e:db.rollback();raise HTTPException(422,str(e))
    except IntegrityError:db.rollback();raise HTTPException(409,"Duplicate or invalid payment allocation")
    return {"id":payment.id,"external_ref":ref,"amount":_money(payment.amount),"status":payment.status,"allocations":[{"invoice_id":i.id,"outstanding":_money(outstanding_balance(db,i.id))} for i in invoices]}


@router.get("/payments")
def list_payments(search:str|None=None,db:Session=Depends(db_session)):
    org=_org(db);q=select(Payment).where(Payment.organization_id==org.id)
    if search:q=q.where(Payment.external_ref.ilike(f"%{search[:100]}%"))
    return [{"id":p.id,"customer_id":p.customer_id,"customer_name":db.get(Customer,p.customer_id).name,"amount":_money(p.amount),"paid_at":p.paid_at.isoformat(),"reference":p.external_ref,"method":p.method,"status":p.status} for p in db.scalars(q.order_by(Payment.paid_at.desc()).limit(500))]


@router.post("/predictions/invoice/{invoice_id}")
def predict_invoice(invoice_id:int,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if inv.lifecycle_status!="issued":raise HTTPException(409,"Risk prediction is available for issued invoices only")
    if inv.payment_status=="paid" or (inv.due_date<_today(org) and inv.payment_status!="paid"):
        raise HTTPException(409,"Due-date payment outcome is already observable; do not create a future-risk prediction")
    result=_maybe_predict(db,org,inv)
    if not result:raise HTTPException(503,"No trained model artifact is available")
    _audit(db,org.id,"invoice",inv.id,"risk_prediction_created",{"model_version":result["model_version"]});db.commit()
    return {k:v for k,v in result.items() if k!="feature_values"}|{"prediction_timestamp":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),"invoice_id":inv.id,"prediction_time":"invoice issuance feature snapshot; manual rerun uses currently available history","amount_outstanding":_money(outstanding_balance(db,inv.id))}


@router.post("/predictions/batch")
def batch_predict(invoice_ids:list[int]=Body(...),db:Session=Depends(db_session)):
    if len(invoice_ids)>100:raise HTTPException(413,"Batch limit is 100 invoices")
    return [predict_invoice(i,db) for i in invoice_ids]


@router.get("/models/health")
def model_health():
    try:b=load_bundle();m=load_metadata();return {"available":True,"version":b["version"],"selected_model":b["selected_model"],"dataset_kind":m["dataset_kind"]}
    except FileNotFoundError:return {"available":False,"detail":"Train a local model with the documented command"}


@router.get("/models/metadata")
def model_metadata():
    try:
        m=load_metadata();return {k:m[k] for k in ["version","selected_model","dataset_kind","dataset_path","dataset_sha256","row_count","feature_count","features","training_issue_end","validation_issue_range","test_issue_range","training_labels_observable_before","validation_labels_observable_before","train_rows","validation_rows","test_rows","validation_permutation_importance","limitations"]}
    except FileNotFoundError:raise HTTPException(503,"Model metadata unavailable")


@router.get("/models/comparison")
def model_comparison():
    try:return load_metadata()["comparison"]
    except FileNotFoundError:raise HTTPException(503,"Model evaluation unavailable")


@router.get("/models/metrics")
def model_metrics():
    try:return load_metadata()["test_metrics"]
    except FileNotFoundError:raise HTTPException(503,"Model evaluation unavailable")


def _promise_dict(p):return {"id":p.id,"invoice_id":p.invoice_id,"promised_amount":_money(p.promised_amount),"promised_date":p.promised_date.isoformat(),"status":p.status,"notes":p.notes}


@router.post("/promises",status_code=201)
def create_promise(body:PromiseIn,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,body.invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if body.promised_amount>outstanding_balance(db,inv.id):raise HTTPException(422,"Promise exceeds outstanding principal")
    p=PromiseToPay(organization_id=org.id,invoice_id=inv.id,promised_amount=body.promised_amount,promised_date=body.promised_date,notes=body.notes,status="open",created_at=datetime.now())
    db.add(p);db.flush();_audit(db,org.id,"promise",p.id,"created",body.model_dump(mode="json"));db.commit();return _promise_dict(p)


@router.get("/promises")
def list_promises(status:str|None=None,db:Session=Depends(db_session)):
    org=_org(db);today=_today(org);rows=list(db.scalars(select(PromiseToPay).where(PromiseToPay.organization_id==org.id).order_by(PromiseToPay.promised_date)))
    for p in rows:
        if p.status in ("open","rescheduled") and p.promised_date<today and outstanding_balance(db,p.invoice_id)>0:
            p.status="broken";_audit(db,org.id,"promise",p.id,"broken",{"promised_date":p.promised_date.isoformat()})
    db.commit();return [_promise_dict(p) for p in rows if status is None or p.status==status]


@router.post("/promises/{promise_id}/reschedule")
def reschedule_promise(promise_id:int,promised_date:date,notes:str|None=None,db:Session=Depends(db_session)):
    org=_org(db);p=db.get(PromiseToPay,promise_id)
    if not p or p.organization_id!=org.id:raise HTTPException(404,"Promise not found")
    if p.status not in ("open","broken","rescheduled"):raise HTTPException(409,"Promise cannot be rescheduled")
    p.promised_date=promised_date;p.status="rescheduled";p.notes=notes or p.notes;_audit(db,org.id,"promise",p.id,"rescheduled",{"date":promised_date.isoformat()});db.commit();return _promise_dict(p)


def _reminder_dict(e):return {"id":e.id,"invoice_id":e.invoice_id,"scheduled_for":e.scheduled_for.isoformat(),"status":e.status,"channel":e.channel,"attempts":e.attempts,"subject":e.subject,"last_error":e.last_error}


@router.get("/reminder-policies")
def get_reminder_policies(db:Session=Depends(db_session)):
    org=_org(db);return [{"id":p.id,"name":p.name,"days_from_due":p.days_from_due,"channel":"demo_outbox","active":p.active,"template_subject":p.template_subject,"template_body":p.template_body} for p in db.scalars(select(ReminderPolicy).where(ReminderPolicy.organization_id==org.id).order_by(ReminderPolicy.days_from_due))]


@router.post("/reminder-policies",status_code=201)
def create_reminder_policy(body:ReminderPolicyIn,db:Session=Depends(db_session)):
    org=_org(db);p=ReminderPolicy(organization_id=org.id,name=body.name,days_from_due=body.days_from_due,channel="demo_outbox",active=body.active,template_subject=body.template_subject,template_body=body.template_body)
    db.add(p)
    try:db.flush();db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Reminder policy name already exists")
    return {"id":p.id,"name":p.name,"days_from_due":p.days_from_due,"active":p.active,"channel":"demo_outbox"}


@router.patch("/reminder-policies/{policy_id}")
def update_reminder_policy(policy_id:int,body:ReminderPolicyIn,db:Session=Depends(db_session)):
    org=_org(db);p=db.get(ReminderPolicy,policy_id)
    if not p or p.organization_id!=org.id:raise HTTPException(404,"Policy not found")
    for k,v in body.model_dump().items():setattr(p,k,v)
    p.channel="demo_outbox";db.commit();return {"id":p.id,"name":p.name,"days_from_due":p.days_from_due,"active":p.active,"channel":p.channel}


@router.post("/reminders/outbox/{message_id}/retry")
def retry_outbox(message_id:int,db:Session=Depends(db_session)):
    org=_org(db);message=db.get(EmailOutbox,message_id)
    if not message or message.organization_id!=org.id:raise HTTPException(404,"Outbox message not found")
    if message.status not in ("failed","queued"):raise HTTPException(409,"Only failed or queued messages can be retried")
    event=db.get(ReminderEvent,message.reminder_event_id)
    invoice=db.get(Invoice,event.invoice_id)
    if not invoice or outstanding_balance(db,event.invoice_id)<=0 or invoice.dispute_status=="open":
        message.status="cancelled";event.status="cancelled"
    else:
        promise=db.scalar(select(PromiseToPay.id).where(PromiseToPay.invoice_id==event.invoice_id,PromiseToPay.status.in_(["open","rescheduled"]),PromiseToPay.promised_date>=_today(_org(db))).limit(1))
        if promise:message.status="cancelled";event.status="cancelled"
        else:message.status="queued";event.status="queued";event.last_error=None
    db.commit();delivery=deliver_queued_emails(db,only_message_id=message.id,limit=1)
    return {"id":message.id,"status":message.status,"attempts":event.attempts,"delivery":delivery}


def render_reminder(db,event,simulated=False):
    inv=db.get(Invoice,event.invoice_id);cust=db.get(Customer,inv.customer_id);org=db.get(Organization,event.organization_id)
    amount=_money(outstanding_balance(db,inv.id)); days=max(0,(_today(org)-inv.due_date).days)
    vals={"customer_name":cust.name,"company_name":cust.company_name or cust.name,"invoice_number":inv.invoice_number,
        "due_date":inv.due_date.isoformat(),"outstanding_amount":f"₹{amount}","days_overdue":str(days),
        "business_contact":org.business_email or "accounts team"}
    pol=db.get(ReminderPolicy,event.policy_id) if event.policy_id else None
    subject=pol.template_subject if pol else "Payment reminder for invoice {{invoice_number}}"
    body=pol.template_body if pol else "Dear {{customer_name}}, invoice {{invoice_number}} has an outstanding balance of {{outstanding_amount}}. It was due {{due_date}}. Please contact {{business_contact}} if you need assistance."
    for key,val in vals.items(): subject=subject.replace("{{"+key+"}}",val);body=body.replace("{{"+key+"}}",val)
    return subject,body,cust.email or "not-provided@local.invalid"


def _setting_value(db,org_id,key,default=""):
    row=db.scalar(select(AppSetting).where(AppSetting.organization_id==org_id,AppSetting.key==key))
    return row.value if row else default


def _set_setting(db,org_id,key,value):
    row=db.scalar(select(AppSetting).where(AppSetting.organization_id==org_id,AppSetting.key==key))
    if row: row.value=str(value)
    else: db.add(AppSetting(organization_id=org_id,key=key,value=str(value)))


def _email_live_enabled(db,org):
    return live_delivery_ready(app_enabled=_setting_value(db,org.id,"email_live_enabled","false").lower() in ("true","1","yes","on"))


def _delivery_recipient(db,org,customer):
    return effective_recipient(customer.email,demo_workspace=bool(org.demo_workspace))


def _render_email_content(db,event):
    inv=db.get(Invoice,event.invoice_id);org=db.get(Organization,event.organization_id);customer=db.get(Customer,inv.customer_id)
    subject,body,_customer_address=render_reminder(db,event)
    amount=_money(outstanding_balance(db,inv.id))
    contact=" · ".join(x for x in (org.business_email,org.business_phone) if x) or "your accounts team"
    instructions=_setting_value(db,org.id,"email_payment_instructions","Please follow the payment instructions shown on your invoice. Contact our accounts team if you need a copy.")
    body=f"{body}\n\nPayment instructions: {instructions}\n\nQuestions? Contact {contact}."
    html=render_html_email(organization=org.name,subject=subject,body=body,invoice_number=inv.invoice_number,
        customer_name=customer.name,due_date=inv.due_date.isoformat(),outstanding_amount=f"₹{amount}",
        payment_instructions=instructions,contact=contact)
    return subject,body,html,customer,org


def email_automation_status(db:Session):
    org=_org(db);config=smtp_config();readiness=smtp_readiness(config)
    app_enabled=_setting_value(db,org.id,"email_live_enabled","false").lower() in ("true","1","yes","on")
    return {**readiness,"live_enabled":_email_live_enabled(db,org),"live_enabled_in_app":app_enabled,
        "smtp_connection_status":"not_tested","test_recipient":config.test_recipient if valid_email(config.test_recipient) else None,
        "payment_instructions":_setting_value(db,org.id,"email_payment_instructions","Please follow the payment instructions shown on your invoice. Contact our accounts team if you need a copy.")}


def deliver_queued_emails(db:Session,*,only_message_id:int|None=None,limit:int=1):
    """Deliver a small bounded batch; scheduled ticks send at most one item."""
    org=_org(db)
    if not _email_live_enabled(db,org):
        return {"sent":0,"failed":0,"skipped":0,"transport":"demo","detail":"Live delivery is not enabled; messages remain in the local outbox."}
    q=select(EmailOutbox).where(EmailOutbox.organization_id==org.id,EmailOutbox.status=="queued")
    if only_message_id is not None: q=q.where(EmailOutbox.id==only_message_id)
    messages=list(db.scalars(q.order_by(EmailOutbox.created_at,EmailOutbox.id).limit(max(1,min(limit,10)))))
    sent=failed=skipped=0
    for message in messages:
        event=db.get(ReminderEvent,message.reminder_event_id);inv=db.get(Invoice,event.invoice_id) if event else None
        if not event or not inv or inv.lifecycle_status!="issued" or outstanding_balance(db,inv.id)<=0 or inv.dispute_status=="open":
            message.status="cancelled"
            if event:event.status="cancelled"
            db.commit();skipped+=1;continue
        promise=db.scalar(select(PromiseToPay).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled"]),PromiseToPay.promised_date>=_today(org)).limit(1))
        if promise:
            message.status="cancelled";event.status="cancelled";db.commit();skipped+=1;continue
        try:
            subject,body,html,customer,org=_render_email_content(db,event)
            recipient=_delivery_recipient(db,org,customer)
        except Exception as exc:
            message.status="failed";event.status="failed";event.last_error=f"Delivery preparation failed ({type(exc).__name__})"[:1000]
            db.commit();failed+=1;continue
        message.subject=subject;message.body=body;message.html_body=html;message.recipient=recipient
        message.status="sending";event.status="sending";event.attempts+=1;event.last_error=None
        db.commit()
        try:
            send_email(recipient=recipient,subject=subject,text_body=body,html_body=html,
                message_id=f"<hisaab-outbox-{message.id}@{smtp_config().username.rsplit('@',1)[-1]}>")
            now=datetime.now(timezone.utc).replace(tzinfo=None);message.status="sent";message.sent_at=now;event.status="sent";event.sent_at=now;db.commit();sent+=1
        except Exception as exc:
            # Do not persist SMTP response text: providers may echo addresses or message data.
            message.status="failed";event.status="failed";event.last_error=f"SMTP delivery failed ({type(exc).__name__})"[:1000];db.commit();failed+=1
    return {"sent":sent,"failed":failed,"skipped":skipped,"transport":"smtp"}


def run_reminder_scheduler(db:Session,as_of:date|None=None):
    org=_org(db);today=as_of or _today(org)
    enabled=db.scalar(select(AppSetting).where(AppSetting.organization_id==org.id,AppSetting.key=="reminders_enabled"))
    if enabled and enabled.value.lower() not in ("true","1","yes","on"):
        return {"created":0,"queued_to_demo_outbox":0,"cancelled":0,"paused":True,"as_of":today.isoformat(),"transport":"outbox; delivery handled separately"}
    policies=list(db.scalars(select(ReminderPolicy).where(ReminderPolicy.organization_id==org.id,ReminderPolicy.active.is_(True))))
    if not policies:
        for offset,label in [(-3,"D-3 Friendly"),(-1,"D-1 Due tomorrow"),(0,"D0 Due today"),(1,"D+1 Overdue"),(3,"D+3 Follow-up"),(7,"D+7 Escalation")]:
            policies.append(ReminderPolicy(organization_id=org.id,name=label,days_from_due=offset,channel="demo_outbox"))
        db.add_all(policies);db.flush()
    invoices=list(db.scalars(select(Invoice).where(Invoice.organization_id==org.id,Invoice.lifecycle_status=="issued")))
    created=queued=cancelled=0
    for inv in invoices:
        balance=outstanding_balance(db,inv.id)
        existing=list(db.scalars(select(ReminderEvent).where(ReminderEvent.invoice_id==inv.id,ReminderEvent.status.in_(["scheduled","queued"]))))
        if balance<=0 or inv.dispute_status=="open":
            _cancel_reminders(db,inv.id)
            for event in existing:event.status="cancelled";cancelled+=1
            continue
        promise=db.scalar(select(PromiseToPay).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled"]),PromiseToPay.promised_date>=today).order_by(PromiseToPay.promised_date).limit(1))
        if promise:
            _cancel_reminders(db,inv.id)
            continue
        for policy in policies:
            target=inv.due_date+timedelta(days=policy.days_from_due)
            if target<inv.issue_date or target>today:continue
            event=db.scalar(select(ReminderEvent).where(ReminderEvent.invoice_id==inv.id,ReminderEvent.policy_id==policy.id,ReminderEvent.scheduled_for==datetime.combine(target,time.min)))
            if not event:
                event=ReminderEvent(organization_id=org.id,invoice_id=inv.id,policy_id=policy.id,scheduled_for=datetime.combine(target,time.min),status="scheduled",channel="demo_outbox")
                db.add(event);db.flush();created+=1
            elif event.status=="cancelled":
                event.status="scheduled"
            if event.status in ("scheduled","queued"):
                subject,body,html,customer,message_org=_render_email_content(db,event)
                recipient=_delivery_recipient(db,message_org,customer) if _email_live_enabled(db,message_org) else (customer.email or "not-provided@local.invalid")
                old_message=db.scalar(select(EmailOutbox).where(EmailOutbox.reminder_event_id==event.id))
                event.subject=subject;event.rendered_body=body;event.status="queued";event.channel="smtp" if _email_live_enabled(db,org) else "demo_outbox"
                if not old_message:
                    db.add(EmailOutbox(organization_id=org.id,reminder_event_id=event.id,recipient=recipient,subject=subject,body=body,html_body=html,status="queued"));queued+=1
                elif old_message.status in ("cancelled","queued"):
                    if old_message.status=="cancelled":queued+=1
                    old_message.status="queued";old_message.recipient=recipient;old_message.subject=subject;old_message.body=body;old_message.html_body=html
    manual=list(db.scalars(select(ReminderEvent).where(ReminderEvent.organization_id==org.id,ReminderEvent.policy_id.is_(None),ReminderEvent.status=="scheduled",func.date(ReminderEvent.scheduled_for)<=today.isoformat())))
    for event in manual:
        inv=db.get(Invoice,event.invoice_id)
        if not inv or outstanding_balance(db,inv.id)<=0 or inv.dispute_status=="open":
            event.status="cancelled";cancelled+=1
            message=db.scalar(select(EmailOutbox).where(EmailOutbox.reminder_event_id==event.id))
            if message and message.status=="queued":message.status="cancelled"
            continue
        promise=db.scalar(select(PromiseToPay).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled"]),PromiseToPay.promised_date>=today).limit(1))
        if promise:
            event.status="cancelled";continue
        subject,body,html,customer,message_org=_render_email_content(db,event);recipient=_delivery_recipient(db,message_org,customer) if _email_live_enabled(db,message_org) else (customer.email or "not-provided@local.invalid")
        event.subject=subject;event.rendered_body=body;event.status="queued"
        old_message=db.scalar(select(EmailOutbox).where(EmailOutbox.reminder_event_id==event.id))
        if not old_message:
            db.add(EmailOutbox(organization_id=org.id,reminder_event_id=event.id,recipient=recipient,subject=subject,body=body,html_body=html,status="queued"));queued+=1
        elif old_message.status=="queued":
            old_message.recipient=recipient;old_message.subject=subject;old_message.body=body;old_message.html_body=html
    db.commit();return {"created":created,"queued_to_demo_outbox":queued,"cancelled":cancelled,"as_of":today.isoformat(),"transport":"outbox; delivery handled separately"}


@router.post("/reminders/run")
def run_scheduler(db:Session=Depends(db_session)):
    scheduled=run_reminder_scheduler(db)
    delivered=deliver_queued_emails(db,limit=1)
    return {**scheduled,"delivery":delivered}


@router.get("/reminders")
def reminder_list(status:str|None=None,db:Session=Depends(db_session)):
    org=_org(db);q=select(ReminderEvent).where(ReminderEvent.organization_id==org.id)
    if status:q=q.where(ReminderEvent.status==status)
    return [_reminder_dict(e)|{"customer_name":db.get(Customer,db.get(Invoice,e.invoice_id).customer_id).name,"invoice_number":db.get(Invoice,e.invoice_id).invoice_number} for e in db.scalars(q.order_by(ReminderEvent.scheduled_for.desc()).limit(500))]


@router.get("/reminders/outbox")
def outbox(db:Session=Depends(db_session)):
    org=_org(db);result=[]
    for m in db.scalars(select(EmailOutbox).where(EmailOutbox.organization_id==org.id).order_by(EmailOutbox.created_at.desc()).limit(200)):
        e=db.get(ReminderEvent,m.reminder_event_id);inv=db.get(Invoice,e.invoice_id) if e else None
        result.append({"id":m.id,"event_id":m.reminder_event_id,"invoice_id":e.invoice_id if e else None,"invoice_number":inv.invoice_number if inv else None,
            "scheduled_for":e.scheduled_for.isoformat() if e else None,"recipient":m.recipient,"subject":m.subject,"body":m.body,"html_body":m.html_body,
            "status":m.status,"created_at":m.created_at.isoformat(),"sent_at":m.sent_at.isoformat() if m.sent_at else None,
            "attempts":e.attempts if e else 0,"last_error":e.last_error if e else None})
    return result


@router.get("/email/status")
def email_status(db:Session=Depends(db_session)):
    result=email_automation_status(db)
    result["reminder_schedule"]=[{"id":p["id"],"name":p["name"],"days_from_due":p["days_from_due"],"active":p["active"]} for p in get_reminder_policies(db)]
    return result


@router.post("/email/smtp-test")
def smtp_connection_test():
    return test_smtp_connection()


@router.post("/email/live")
def set_live_email(body:LiveEmailToggle,db:Session=Depends(db_session)):
    org=_org(db)
    if body.enabled:
        if not body.confirmed:raise HTTPException(422,"Confirm that live email will send scheduled messages to the configured recipient policy")
        readiness=smtp_readiness()
        if not readiness["smtp_configured"] or not smtp_config().live_enabled or smtp_config().transport!="smtp":
            raise HTTPException(409,"Set EMAIL_TRANSPORT=smtp, EMAIL_LIVE_ENABLED=true and complete the SMTP/test-recipient configuration first")
    _set_setting(db,org.id,"email_live_enabled","true" if body.enabled else "false")
    _audit(db,org.id,"email_automation",org.id,"live_delivery_enabled" if body.enabled else "live_delivery_disabled",{"enabled":body.enabled})
    db.commit();return email_automation_status(db)


@router.patch("/email/settings")
def update_email_settings(body:EmailSettingsUpdate,db:Session=Depends(db_session)):
    org=_org(db);_set_setting(db,org.id,"email_payment_instructions",body.payment_instructions.strip())
    _audit(db,org.id,"email_automation",org.id,"payment_instructions_updated")
    db.commit();return email_automation_status(db)


@router.get("/email/template-preview")
def email_template_preview(db:Session=Depends(db_session)):
    org=_org(db);contact=" · ".join(x for x in (org.business_email,org.business_phone) if x) or "your accounts team"
    instructions=_setting_value(db,org.id,"email_payment_instructions","Please follow the payment instructions shown on your invoice. Contact our accounts team if you need a copy.")
    subject="Payment reminder for invoice {{invoice_number}}"
    body="This is a preview of the configured reminder layout. Outstanding balance: {{outstanding_amount}}. Due date: {{due_date}}."
    html=render_html_email(organization=org.name,subject=subject,body=body,invoice_number="{{invoice_number}}",customer_name="{{customer_name}}",due_date="{{due_date}}",outstanding_amount="{{outstanding_amount}}",payment_instructions=instructions,contact=contact)
    return {"subject":subject,"body":body+f"\n\nPayment instructions: {instructions}\n\nQuestions? Contact {contact}.","html_body":html,"preview_only":True}


@router.post("/email/send-test")
def send_test_email(body:TestEmailRequest,db:Session=Depends(db_session)):
    org=_org(db)
    if not body.confirm_send:raise HTTPException(422,"Explicit confirmation is required before sending the test email")
    if not _email_live_enabled(db,org):raise HTTPException(409,"Live SMTP delivery is not enabled in both environment and application settings")
    config=smtp_config();recipient=config.test_recipient
    text_body=f"HISAAB AI email test for {org.name}.\n\nThis confirms the configured SMTP delivery path. No invoice or payment was created."
    html=render_html_email(organization=org.name,subject="HISAAB AI email delivery test",body="This confirms the configured SMTP delivery path. No invoice or payment was created.",invoice_number="Test only",customer_name="there",due_date="Not applicable",outstanding_amount="Not applicable",payment_instructions="No payment is requested by this test message.",contact=org.business_email or "your business contact")
    try:send_email(recipient=recipient,subject="HISAAB AI email delivery test",text_body=text_body,html_body=html)
    except Exception as exc:raise HTTPException(502,f"Test email failed ({type(exc).__name__}); inspect SMTP configuration")
    _audit(db,org.id,"email_automation",org.id,"test_email_sent",{"recipient":recipient});db.commit()
    return {"status":"sent","recipient":recipient,"transport":"smtp","message":"Test message accepted by the SMTP server."}


@router.post("/email/outbox/{message_id}/retry")
def retry_email(message_id:int,db:Session=Depends(db_session)):
    org=_org(db);message=db.get(EmailOutbox,message_id)
    if not message or message.organization_id!=org.id:raise HTTPException(404,"Outbox message not found")
    if message.status not in ("failed","queued"):raise HTTPException(409,"Only queued or failed messages can be retried")
    event=db.get(ReminderEvent,message.reminder_event_id)
    if not event:raise HTTPException(409,"Reminder event is no longer available")
    message.status="queued";event.status="queued";event.last_error=None;db.commit()
    result=deliver_queued_emails(db,only_message_id=message.id,limit=1)
    return {"id":message.id,"status":message.status,"attempts":event.attempts,"delivery":result}


@router.get("/invoices/{invoice_id}/reminder-now/preview")
def reminder_now_preview(invoice_id:int,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if inv.dispute_status=="open":raise HTTPException(409,"Resolve the dispute before sending a reminder")
    if outstanding_balance(db,inv.id)<=0:raise HTTPException(409,"Invoice has no outstanding principal")
    if db.scalar(select(PromiseToPay.id).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled"]),PromiseToPay.promised_date>=_today(org))):raise HTTPException(409,"An active promise to pay suppresses routine reminders")
    event=ReminderEvent(organization_id=org.id,invoice_id=inv.id,policy_id=None,scheduled_for=datetime.now(timezone.utc).replace(tzinfo=None),status="preview",channel="manual")
    subject,text_body,html,customer,_=_render_email_content(db,event)
    live=_email_live_enabled(db,org)
    recipient=_delivery_recipient(db,org,customer) if live else (customer.email or "not-provided@local.invalid")
    return {"invoice_id":inv.id,"subject":subject,"body":text_body,"html_body":html,"recipient":recipient,"transport":"smtp" if live else "demo outbox","requires_confirmation":live,"warning":"For a demo workspace, live delivery is redirected to EMAIL_TEST_RECIPIENT." if live and org.demo_workspace else None}


@router.post("/invoices/{invoice_id}/reminder-now")
def send_reminder_now(invoice_id:int,body:SendReminderNowRequest,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if inv.dispute_status=="open":raise HTTPException(409,"Resolve the dispute before sending a reminder")
    if outstanding_balance(db,inv.id)<=0:raise HTTPException(409,"Invoice has no outstanding principal")
    if db.scalar(select(PromiseToPay.id).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled"]),PromiseToPay.promised_date>=_today(org))):raise HTTPException(409,"An active promise to pay suppresses routine reminders")
    live=_email_live_enabled(db,org);event=ReminderEvent(organization_id=org.id,invoice_id=inv.id,policy_id=None,scheduled_for=datetime.now(timezone.utc).replace(tzinfo=None),status="queued",channel="smtp" if live else "demo_outbox")
    db.add(event);db.flush();subject,text_body,html,customer,_=_render_email_content(db,event)
    recipient=_delivery_recipient(db,org,customer) if live else (customer.email or "not-provided@local.invalid")
    if live:
        if not body.confirm_send:raise HTTPException(422,"Confirm before sending a real reminder")
        if body.confirmed_recipient!=recipient:raise HTTPException(422,"Confirmed recipient does not match the previewed allowlisted recipient")
    event.subject=subject;event.rendered_body=text_body
    message=EmailOutbox(organization_id=org.id,reminder_event_id=event.id,recipient=recipient,subject=subject,body=text_body,html_body=html,status="queued")
    db.add(message);_audit(db,org.id,"invoice",inv.id,"reminder_send_requested",{"transport":"smtp" if live else "demo_outbox","recipient":recipient});db.commit()
    delivery=deliver_queued_emails(db,only_message_id=message.id,limit=1) if live else {"sent":0,"failed":0,"transport":"demo","detail":"Saved to the local preview outbox; no email sent."}
    return {"message_id":message.id,"event_id":event.id,"recipient":recipient,"status":message.status,"delivery":delivery}


@router.get("/reminders/{event_id}/preview")
def reminder_preview(event_id:int,db:Session=Depends(db_session)):
    org=_org(db);e=db.get(ReminderEvent,event_id)
    if not e or e.organization_id!=org.id:raise HTTPException(404,"Reminder not found")
    subject,body,html,customer,_=_render_email_content(db,e);live=_email_live_enabled(db,org)
    to=_delivery_recipient(db,org,customer) if live else (customer.email or "not-provided@local.invalid")
    return {"transport":"smtp" if live else "demo preview only","to":to,"subject":subject,"body":body,"html_body":html,"requires_confirmation":live}


@router.post("/reminders/simulate")
def simulate_reminders(days_offset:int=Query(...,ge=-30,le=90),db:Session=Depends(db_session)):
    org=_org(db);sim_day=_today(org)+timedelta(days=days_offset);policies=list(db.scalars(select(ReminderPolicy).where(ReminderPolicy.organization_id==org.id,ReminderPolicy.active.is_(True))))
    if not policies: return {"simulation":True,"simulated_date":sim_day.isoformat(),"events":[],"note":"Run scheduler once to install default reminder policies."}
    events=[]
    for inv in db.scalars(select(Invoice).where(Invoice.organization_id==org.id,Invoice.lifecycle_status=="issued")):
        if outstanding_balance(db,inv.id)<=0 or inv.dispute_status=="open":continue
        for pol in policies:
            target=inv.due_date+timedelta(days=pol.days_from_due)
            if target==sim_day:
                fake=ReminderEvent(organization_id=org.id,invoice_id=inv.id,policy_id=pol.id,scheduled_for=datetime.combine(target,time.min),status="simulated",channel="demo_preview")
                subject,body,to=render_reminder(db,fake,True);events.append({"invoice_id":inv.id,"scheduled_for":target.isoformat(),"recipient":to,"subject":subject,"body":body,"action":"preview only"})
    return {"simulation":True,"simulated_date":sim_day.isoformat(),"events":events,"note":"Simulation did not change system time, persist reminders, or send messages."}


@router.post("/reminders/{event_id}/queue")
def queue_reminder(event_id:int,db:Session=Depends(db_session)):
    org=_org(db);e=db.get(ReminderEvent,event_id)
    if not e or e.organization_id!=org.id:raise HTTPException(404,"Reminder not found")
    if outstanding_balance(db,e.invoice_id)<=0:e.status="cancelled";db.commit();return _reminder_dict(e)
    old=db.scalar(select(EmailOutbox).where(EmailOutbox.reminder_event_id==e.id))
    if not old:
        sub,text_body,html,customer,_=_render_email_content(db,e);to=_delivery_recipient(db,org,customer) if _email_live_enabled(db,org) else (customer.email or "not-provided@local.invalid")
        e.subject=sub;e.rendered_body=text_body;e.status="queued";db.add(EmailOutbox(organization_id=org.id,reminder_event_id=e.id,recipient=to,subject=sub,body=text_body,html_body=html,status="queued"))
    db.commit();return _reminder_dict(e)


@router.get("/collection")
def collection_queue(search:str|None=None,view:str|None=None,db:Session=Depends(db_session)):
    org=_org(db);items=_collection_rows(db,org,_today(org))
    recent=[]
    if view in (None,"recently_collected"):
        cutoff=datetime.combine(_today(org)-timedelta(days=30),time.min)
        rows=db.execute(select(Invoice,Payment,PaymentAllocation.amount).join(PaymentAllocation,PaymentAllocation.invoice_id==Invoice.id).join(Payment,Payment.id==PaymentAllocation.payment_id).where(
            Invoice.organization_id==org.id,Payment.status=="settled",Payment.paid_at>=cutoff).order_by(Payment.paid_at.desc()).limit(100)).all()
        for inv,pay,amount in rows:
            recent.append({"invoice_id":inv.id,"invoice_number":inv.invoice_number,"customer_id":inv.customer_id,"customer_name":db.get(Customer,inv.customer_id).name,
                "due_date":inv.due_date.isoformat(),"days_from_due":0,"outstanding":_money(outstanding_balance(db,inv.id)),"risk_probability":0.0,"risk_category":"low","view":"recently_collected","priority_score":0,
                "reason":f"Verified allocation of ₹{_money(amount)} recorded {pay.paid_at.date().isoformat()}.","disputed":False})
    if view=="recently_collected":items=recent
    if search:items=[x for x in items if search.lower() in x["customer_name"].lower() or search.lower() in x["invoice_number"].lower()]
    elif view and view!="recently_collected":items=[x for x in items if x["view"]==view]
    return {"items":items,"count":len(items),"priority_score_definition":"Outstanding INR × risk probability before due; overdue balances are weighted by age. Triage ranking only, not expected loss."}


def _collection_rows(db,org,today):
    result=[]
    for inv in db.scalars(select(Invoice).where(Invoice.organization_id==org.id,Invoice.lifecycle_status=="issued")):
        balance=outstanding_balance(db,inv.id)
        if not balance:continue
        days=(today-inv.due_date).days; risk=db.scalar(select(RiskPrediction).where(RiskPrediction.invoice_id==inv.id).order_by(RiskPrediction.created_at.desc()).limit(1))
        risk_known=inv.due_date<today or inv.payment_status=="paid"
        prob=Decimal(str(risk.probability_late)) if risk and not risk_known else (Decimal("0.5") if not risk_known else None)
        promise=db.scalar(select(PromiseToPay).where(PromiseToPay.invoice_id==inv.id,PromiseToPay.status.in_(["open","rescheduled","broken"])).order_by(PromiseToPay.promised_date).limit(1))
        if promise and promise.status in ("open","rescheduled") and promise.promised_date<today:
            paid_on_time=db.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount),0)).join(Payment,Payment.id==PaymentAllocation.payment_id).where(
                PaymentAllocation.invoice_id==inv.id,Payment.status=="settled",Payment.paid_at>promise.created_at,
                Payment.paid_at<=datetime.combine(promise.promised_date,time.max))) or 0
            if Decimal(str(paid_on_time))<promise.promised_amount:
                promise.status="broken";_audit(db,org.id,"promise",promise.id,"broken",{"promised_date":promise.promised_date.isoformat()})
        if inv.dispute_status=="open":view="disputed";reason="Dispute open; review before contact.";score=Decimal(0)
        elif promise and promise.status=="broken":view="broken_promises";reason=f"Payment promise dated {promise.promised_date} was missed.";score=balance*(Decimal(1)+Decimal(max(days,0))/30)
        elif promise and promise.status in ("open","rescheduled"):view="promise_to_pay";reason=f"Active payment commitment for {promise.promised_date}; suppress routine reminders until then.";score=balance*(prob or Decimal("0.5"))
        elif days>0:view="overdue";reason=f"{days} days overdue; outstanding balance ₹{_money(balance)}.";score=balance*(Decimal(1)+Decimal(days)/30)
        elif days==0:view="due_today";reason="Invoice due today; confirm payment plan.";score=balance*(prob or Decimal("0.5"))
        elif days>=-7:view="due_soon";reason=f"Due in {abs(days)} days; predicted late risk {float(prob):.0%}.";score=balance*(prob or Decimal("0.5"))
        elif prob is not None and prob>=Decimal("0.7"):view="high_risk";reason=f"High issuance-time late-payment risk ({float(prob):.0%}) with ₹{_money(balance)} outstanding.";score=balance*prob
        else:view="follow_up";reason="Outstanding amount requires review.";score=balance*prob
        result.append({"invoice_id":inv.id,"invoice_number":inv.invoice_number,"customer_id":inv.customer_id,"customer_name":db.get(Customer,inv.customer_id).name,
            "due_date":inv.due_date.isoformat(),"days_from_due":days,"outstanding":_money(balance),"risk_probability":float(prob) if prob is not None else None,"risk_category":"known_overdue" if risk_known else "high" if prob>=Decimal(".7") else "medium" if prob>=Decimal(".4") else "low",
            "promise":_promise_dict(promise) if promise else None,"view":view,"priority_score":round(float(score),2),"reason":reason,"disputed":inv.dispute_status=="open"})
    return sorted(result,key=lambda x:(-x["priority_score"],x["due_date"]))


@router.patch("/invoices/{invoice_id}/dispute")
def dispute_invoice(invoice_id:int,open:bool=Query(True),note:str|None=None,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id)
    if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    inv.dispute_status="open" if open else "resolved";_audit(db,org.id,"invoice",inv.id,"dispute_status_changed",{"status":inv.dispute_status,"note":note});db.commit();return _invoice_dict(db,inv)


@router.get("/interest/policies")
def interest_policies(db:Session=Depends(db_session)):
    org=_org(db);return [{"id":p.id,"name":p.name,"annual_rate_percent":str(p.annual_rate_percent),"grace_days":p.grace_days,"effective_date":p.effective_date.isoformat(),"active":p.active,"contractual_terms_confirmed":p.contractual_terms_confirmed} for p in db.scalars(select(InterestPolicy).where(InterestPolicy.organization_id==org.id))]


@router.post("/interest/policies",status_code=201)
def create_interest_policy(body:InterestPolicyIn,db:Session=Depends(db_session)):
    org=_org(db)
    if not body.contractual_terms_confirmed:raise HTTPException(422,"Confirm applicable contractual terms before creating a charge policy")
    if body.effective_date<_today(org):raise HTTPException(422,"Interest policy cannot be retroactive")
    p=InterestPolicy(organization_id=org.id,name=body.name,annual_rate_percent=body.annual_rate_percent,grace_days=body.grace_days,effective_date=body.effective_date,contractual_terms_confirmed=True,active=False)
    db.add(p);db.flush();_audit(db,org.id,"interest_policy",p.id,"created_disabled",{"name":p.name});db.commit();return {"id":p.id,"active":p.active,"effective_date":p.effective_date.isoformat()}


@router.post("/interest/policies/{policy_id}/activate")
def activate_interest_policy(policy_id:int,confirm_contractual_terms:bool=Query(False),db:Session=Depends(db_session)):
    org=_org(db);p=db.get(InterestPolicy,policy_id)
    if not p or p.organization_id!=org.id:raise HTTPException(404,"Interest policy not found")
    if not confirm_contractual_terms or not p.contractual_terms_confirmed:raise HTTPException(422,"Explicit confirmation of applicable written terms is required")
    if p.effective_date<_today(org):raise HTTPException(422,"Retroactive interest policies are prohibited")
    p.active=True;_audit(db,org.id,"interest_policy",p.id,"activated",{"effective_date":p.effective_date.isoformat()});db.commit();return {"id":p.id,"active":p.active}


def _interest_preview(db,inv,pol,today):
    start=max(inv.due_date+timedelta(days=pol.grace_days+1),pol.effective_date);end=today
    if end<=start:return Decimal("0.00"),Decimal(0),0
    bal=outstanding_balance(db,inv.id); principal=bal; start_dt=datetime.combine(start,time.min)
    changes=db.execute(select(Payment.paid_at,PaymentAllocation.amount).join(PaymentAllocation,PaymentAllocation.payment_id==Payment.id).where(PaymentAllocation.invoice_id==inv.id,Payment.status=="settled",Payment.paid_at>=start_dt,Payment.paid_at<datetime.combine(end,time.max)).order_by(Payment.paid_at)).all()
    # Reconstruct principal at period start, then reduce by each later verified allocation.
    paid_after=sum((a for _,a in changes),Decimal(0)); principal+=paid_after
    cursor=start; total=Decimal(0)
    for paid_at,amount in changes:
        day=max(cursor,paid_at.date());days=max(0,(day-cursor).days)
        total+=(principal*pol.annual_rate_percent/Decimal(100)/Decimal(365))*days
        principal=max(Decimal(0),principal-amount);cursor=day
    days=max(0,(end-cursor).days);total+=(principal*pol.annual_rate_percent/Decimal(100)/Decimal(365))*days
    return total.quantize(CENT,rounding=ROUND_HALF_UP),bal,(end-start).days


@router.post("/interest/preview")
def interest_preview(invoice_id:int,policy_id:int,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,invoice_id);pol=db.get(InterestPolicy,policy_id)
    if not inv or inv.organization_id!=org.id or not pol or pol.organization_id!=org.id:raise HTTPException(404,"Invoice or policy not found")
    charge,principal,days=_interest_preview(db,inv,pol,_today(org))
    return {"invoice_id":inv.id,"policy_id":pol.id,"outstanding_principal":_money(principal),"annual_rate_percent":str(pol.annual_rate_percent),"eligible_days":days,"simple_interest_preview":_money(charge),"approved_charge":False,"message":"Preview only. Obtain contractual/legal review and explicit approval before posting. No compounding."}


@router.post("/interest/approve")
def approve_interest(body:InterestApproval,db:Session=Depends(db_session)):
    org=_org(db);inv=db.get(Invoice,body.invoice_id);pol=db.get(InterestPolicy,body.policy_id)
    if not inv or inv.organization_id!=org.id or not pol or pol.organization_id!=org.id:raise HTTPException(404,"Invoice or policy not found")
    if not body.approved:raise HTTPException(422,"Explicit approval is required to post a calculated charge")
    if not pol.contractual_terms_confirmed:raise HTTPException(409,"Applicable terms were not confirmed")
    amount,principal,days=_interest_preview(db,inv,pol,_today(org))
    rec=InterestAccrualRecord(organization_id=org.id,invoice_id=inv.id,policy_id=pol.id,period_start=max(inv.due_date+timedelta(days=pol.grace_days+1),pol.effective_date),period_end=_today(org),principal=principal,amount=amount,approved=True,status="approved_charge",audit_note=body.note)
    db.add(rec);db.flush();_audit(db,org.id,"interest",rec.id,"approved_charge",{"amount":str(amount),"note":body.note});db.commit();return {"id":rec.id,"amount":_money(amount),"status":rec.status,"separate_from_invoice_principal":True}


@router.post("/interest/records/{record_id}/adjust")
def adjust_interest(record_id:int,action:str=Query(...,pattern="^(waive|reverse)$"),note:str=Query(...,min_length=3,max_length=1000),db:Session=Depends(db_session)):
    org=_org(db);rec=db.get(InterestAccrualRecord,record_id)
    if not rec or rec.organization_id!=org.id:raise HTTPException(404,"Interest record not found")
    if rec.status not in ("approved_charge","preview"):raise HTTPException(409,"Interest record is already adjusted")
    rec.status="waived" if action=="waive" else "reversed";rec.approved=False;rec.audit_note=(rec.audit_note or "")+f"\n{action}: {note}"
    _audit(db,org.id,"interest",rec.id,action,{"note":note});db.commit();return {"id":rec.id,"status":rec.status}


@router.get("/reports/{report_name}")
def report(report_name:str,from_date:date|None=None,to_date:date|None=None,db:Session=Depends(db_session)):
    org=_org(db);today=_today(org);invoices=list(db.scalars(select(Invoice).where(Invoice.organization_id==org.id)))
    if from_date:invoices=[i for i in invoices if i.issue_date>=from_date]
    if to_date:invoices=[i for i in invoices if i.issue_date<=to_date]
    if report_name=="aging":
        result={"not_yet_due":Decimal(0),"1_30":Decimal(0),"31_60":Decimal(0),"61_90":Decimal(0),"over_90":Decimal(0)}
        for inv in invoices:
            bal=outstanding_balance(db,inv.id);days=(today-inv.due_date).days
            k="not_yet_due" if days<=0 else "1_30" if days<=30 else "31_60" if days<=60 else "61_90" if days<=90 else "over_90";result[k]+=bal
        return {k:_money(v) for k,v in result.items()}
    if report_name=="customers":return _top_customers(db,org.id)
    if report_name=="invoices":return [_invoice_dict(db,i) for i in invoices]
    if report_name=="overdue":return [_invoice_dict(db,i) for i in invoices if i.lifecycle_status=="issued" and i.due_date<today and outstanding_balance(db,i.id)>0]
    if report_name=="payments":
        q=select(Payment).where(Payment.organization_id==org.id)
        if from_date:q=q.where(func.date(Payment.paid_at)>=from_date.isoformat())
        if to_date:q=q.where(func.date(Payment.paid_at)<=to_date.isoformat())
        return [{"id":p.id,"reference":p.external_ref,"customer":db.get(Customer,p.customer_id).name,"amount":_money(p.amount),"paid_at":p.paid_at.isoformat(),"status":p.status} for p in db.scalars(q.order_by(Payment.paid_at.desc()))]
    if report_name=="reminders":return [_reminder_dict(e) for e in db.scalars(select(ReminderEvent).where(ReminderEvent.organization_id==org.id))]
    if report_name=="promises":return [_promise_dict(p) for p in db.scalars(select(PromiseToPay).where(PromiseToPay.organization_id==org.id))]
    if report_name=="interest":return [{"id":a.id,"invoice_id":a.invoice_id,"amount":_money(a.amount),"status":a.status,"approved":a.approved} for a in db.scalars(select(InterestAccrualRecord).where(InterestAccrualRecord.organization_id==org.id))]
    if report_name=="risk":return [{"invoice":_invoice_dict(db,db.get(Invoice,p.invoice_id)),"probability_late":float(p.probability_late),"created_at":p.created_at.isoformat()} for p in db.scalars(select(RiskPrediction).where(RiskPrediction.organization_id==org.id))]
    if report_name=="collection":
        q=select(Customer.name,Payment.paid_at,PaymentAllocation.amount,Invoice.invoice_number).join(Invoice,Invoice.customer_id==Customer.id).join(PaymentAllocation,PaymentAllocation.invoice_id==Invoice.id).join(Payment,Payment.id==PaymentAllocation.payment_id).where(Customer.organization_id==org.id,Payment.status=="settled")
        if from_date:q=q.where(func.date(Payment.paid_at)>=from_date.isoformat())
        if to_date:q=q.where(func.date(Payment.paid_at)<=to_date.isoformat())
        return [{"customer":n,"paid_at":p.isoformat(),"allocated_amount":_money(a),"invoice_number":i} for n,p,a,i in db.execute(q.order_by(Payment.paid_at.desc()))]
    if report_name=="reconciliation":
        from .reconciliation_engine import engine as reconciliation_engine
        transactions=reconciliation_engine.get_all()
        return [{"transaction_id":t.get("id"),"reference":t.get("reference"),"reconciliation_status":t.get("reconciliation_status"),"heuristic_match_score":t.get("confidence_score"),"amount":t.get("amount"),"customer":t.get("customer")} for t in transactions]
    raise HTTPException(404,"Unknown report. Available: aging, customers, invoices, overdue, payments, collection, reminders, promises, interest, risk, reconciliation")


@router.get("/reports/{report_name}/csv")
def report_csv(report_name:str,from_date:date|None=None,to_date:date|None=None,db:Session=Depends(db_session)):
    from fastapi.responses import StreamingResponse
    data=report(report_name,from_date=from_date,to_date=to_date,db=db)
    if isinstance(data,dict):data=[data]
    if not data:return StreamingResponse(iter(["no_data\n"]),media_type="text/csv")
    buffer=io.StringIO();writer=csv.DictWriter(buffer,fieldnames=list(data[0].keys()),extrasaction="ignore");writer.writeheader()
    for row in data:
        cells={}
        for k,v in row.items():
            cell=json.dumps(v,default=str) if isinstance(v,(dict,list)) else str(v) if v is not None else ""
            if cell.startswith(("=","+","-","@","\t","\r")):cell="'"+cell
            cells[k]=cell
        writer.writerow(cells)
    return StreamingResponse(iter([buffer.getvalue()]),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename=hisaab_{report_name}.csv"})


@router.get("/settings")
def get_settings(db:Session=Depends(db_session)):
    org=_org(db);settings={s.key:s.value for s in db.scalars(select(AppSetting).where(AppSetting.organization_id==org.id))}
    policies=get_reminder_policies(db)
    safe_settings={k:v for k,v in settings.items() if "password" not in k.lower() and "smtp" not in k.lower() and "secret" not in k.lower()}
    return {"organization":{"name":org.name,"timezone":org.timezone,"currency":org.currency,"default_credit_days":org.default_credit_days,"business_email":org.business_email,"business_phone":org.business_phone},"automation":{"reminders_enabled":settings.get("reminders_enabled","true"),**safe_settings},"reminder_policies":policies,"email":email_automation_status(db),"interest_default_enabled":False,"workspace":"single-organization local demo"}


@router.patch("/settings")
def update_settings(values:dict,db:Session=Depends(db_session)):
    org=_org(db);allowed={"name","timezone","default_credit_days","business_email","business_phone"}
    for k,v in values.items():
        if k in allowed:setattr(org,k,v)
    for k,v in values.items():
        if k.startswith("automation."):
            key=k.split(".",1)[1]
            if key!="reminders_enabled":raise HTTPException(422,"Use the dedicated email automation controls for email delivery settings")
            row=db.scalar(select(AppSetting).where(AppSetting.organization_id==org.id,AppSetting.key==key))
            if row:row.value=str(v)
            else:db.add(AppSetting(organization_id=org.id,key=key,value=str(v)))
    _audit(db,org.id,"settings",org.id,"updated",{k:v for k,v in values.items() if "smtp" not in k.lower() and "password" not in k.lower()});db.commit();return get_settings(db)


@router.post("/reconciliation/references")
def link_reconciliation(payment_id:int,source_reference:str,invoice_id:int|None=None,source_system:str="hisaab_reconciliation",db:Session=Depends(db_session)):
    org=_org(db);payment=db.get(Payment,payment_id)
    if not payment or payment.organization_id!=org.id:raise HTTPException(404,"Payment not found")
    if invoice_id:
        inv=db.get(Invoice,invoice_id)
        if not inv or inv.organization_id!=org.id:raise HTTPException(404,"Invoice not found")
    if source_system=="hisaab_reconciliation":
        from .reconciliation_engine import engine as reconciliation_engine
        if not reconciliation_engine.get_by_id(source_reference):raise HTTPException(404,"Reconciliation transaction was not found; reference was not linked")
    ref=ReconciliationReference(organization_id=org.id,payment_id=payment_id,invoice_id=invoice_id,source_system=source_system,source_reference=source_reference)
    db.add(ref)
    try:db.flush();_audit(db,org.id,"reconciliation_reference",ref.id,"explicitly_linked",{"payment_id":payment_id,"invoice_id":invoice_id});db.commit()
    except IntegrityError:db.rollback();raise HTTPException(409,"Reconciliation reference already linked")
    return {"id":ref.id,"source_reference":ref.source_reference,"payment_id":ref.payment_id,"invoice_id":ref.invoice_id}


@router.post("/demo/seed")
def seed_demo_endpoint(db:Session=Depends(db_session)):
    from backend.demo import seed_demo
    try:return seed_demo(db)
    except ValueError as exc:raise HTTPException(403,str(exc))


@router.post("/demo/reset")
def reset_demo_endpoint(confirm:bool=Query(False),db:Session=Depends(db_session)):
    if not confirm:raise HTTPException(422,"Pass confirm=true to remove only DEMO-* fixtures from the designated demo workspace")
    from backend.demo import seed_demo
    try:return seed_demo(db,reset_demo=True)
    except ValueError as exc:raise HTTPException(403,str(exc))
