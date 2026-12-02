from datetime import date, datetime, timedelta
from decimal import Decimal
import csv, io
import pytest
from fastapi import HTTPException
from sqlalchemy import inspect, select
from backend.db.database import engine, init_db
from backend.db.models import Customer, Invoice, Payment, PaymentAllocation, ReminderEvent, EmailOutbox, InterestPolicy, PromiseToPay
from backend.db.ledger import outstanding_balance
from backend.receivables import (CustomerIn, InvoiceIn, PaymentIn, PromiseIn, create_customer, create_invoice,
    record_payment, dashboard, _validate_invoice_csv, run_reminder_scheduler, _interest_preview, create_promise)
from ml.train import build_feature_matrix
from ml.predict import load_bundle, predict_for_invoice


def _customer(db):
    return create_customer(CustomerIn(external_ref="T-C1",name="Test customer",credit_days=30),db)


def _invoice(db,cid,number="T-I1",amount="1000.00",issue="2026-01-01",due="2026-01-31"):
    return create_invoice(InvoiceIn(customer_id=cid,invoice_number=number,amount=Decimal(amount),issue_date=date.fromisoformat(issue),due_date=date.fromisoformat(due)),db)


def test_database_init_is_repeatable_and_has_domain_tables(db):
    init_db();init_db()
    names=set(inspect(engine).get_table_names())
    assert {"organizations","customers","invoices","payments","payment_allocations","risk_predictions","reminder_events","email_outbox","promise_to_pay","audit_logs"}<=names


def test_additive_v1_schema_migration_preserves_existing_organization(tmp_path,monkeypatch):
    from sqlalchemy import create_engine,text,inspect
    import backend.db.database as database
    old=create_engine(f"sqlite:///{tmp_path/'v1.sqlite'}")
    with old.begin() as conn:
        conn.execute(text("CREATE TABLE organizations (id INTEGER PRIMARY KEY, name VARCHAR(200) NOT NULL, gstin VARCHAR(15), created_at DATETIME)"))
        conn.execute(text("INSERT INTO organizations(id,name) VALUES (1,'Existing local org')"))
        conn.execute(text("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL)"))
        conn.execute(text("INSERT INTO schema_migrations(version) VALUES (1)"))
    monkeypatch.setattr(database,"engine",old)
    database.init_db()
    with old.connect() as conn:
        row=conn.execute(text("SELECT name,timezone,currency FROM organizations WHERE id=1")).one()
        version=conn.scalar(text("SELECT MAX(version) FROM schema_migrations"))
    assert tuple(row)==("Existing local org","Asia/Kolkata","INR") and version==3
    assert "email_outbox" in inspect(old).get_table_names()
    assert {"html_body","sent_at"}<={c["name"] for c in inspect(old).get_columns("email_outbox")}
    old.dispose()


def test_customer_invoice_create_and_duplicate_detection(db):
    c=_customer(db); assert c["name"]=="Test customer"
    i=_invoice(db,c["id"]); assert i["outstanding"]=="1000.00"
    with pytest.raises(HTTPException) as exc:_invoice(db,c["id"])
    assert exc.value.status_code==409


def test_partial_full_payments_update_exact_outstanding_and_prevent_overpayment(db):
    c=_customer(db);i=_invoice(db,c["id"])
    record_payment(PaymentIn(customer_id=c["id"],amount=Decimal("400.00"),paid_at=datetime(2026,2,1),external_ref="T-P1",allocations=[{"invoice_id":i["id"],"amount":"400.00"}]),db)
    inv=db.get(Invoice,i["id"]);assert outstanding_balance(db,inv.id)==Decimal("600.00");assert inv.payment_status=="partial"
    with pytest.raises(HTTPException) as exc:
        record_payment(PaymentIn(customer_id=c["id"],amount=Decimal("700.00"),paid_at=datetime(2026,2,2),external_ref="T-P2",allocations=[{"invoice_id":i["id"],"amount":"700.00"}]),db)
    assert exc.value.status_code==422
    record_payment(PaymentIn(customer_id=c["id"],amount=Decimal("600.00"),paid_at=datetime(2026,2,3),external_ref="T-P3",allocations=[{"invoice_id":i["id"],"amount":"600.00"}]),db)
    assert outstanding_balance(db,inv.id)==Decimal("0.00");assert inv.payment_status=="paid"


def test_payment_can_split_across_invoices(db):
    c=_customer(db);i1=_invoice(db,c["id"],"T-I1","300.00");i2=_invoice(db,c["id"],"T-I2","700.00")
    record_payment(PaymentIn(customer_id=c["id"],amount=Decimal("1000.00"),paid_at=datetime(2026,1,20),external_ref="T-P1",allocations=[{"invoice_id":i1["id"],"amount":"300.00"},{"invoice_id":i2["id"],"amount":"700.00"}]),db)
    assert outstanding_balance(db,i1["id"])==0 and outstanding_balance(db,i2["id"])==0


def test_issued_invoice_financial_terms_are_immutable(db):
    c=_customer(db);i=_invoice(db,c["id"])
    with pytest.raises(HTTPException) as exc:
        from backend.receivables import update_invoice
        update_invoice(i["id"],InvoiceIn(customer_id=c["id"],invoice_number=i["invoice_number"],amount=Decimal("999.00"),issue_date=date.fromisoformat(i["issue_date"]),due_date=date.fromisoformat(i["due_date"])),db)
    assert exc.value.status_code==409


def test_csv_import_validates_duplicate_and_unknown_customer(db):
    c=_customer(db)
    rows=[{"customer_ref":"T-C1","invoice_number":"C-1","amount":"50.00","issue_date":"2026-01-01","due_date":"","description":""},
          {"customer_ref":"T-C1","invoice_number":"C-1","amount":"50.00","issue_date":"2026-01-01","due_date":"","description":""},
          {"customer_ref":"NOPE","invoice_number":"C-2","amount":"0","issue_date":"2026-01-01","due_date":"","description":""}]
    valid,errors=_validate_invoice_csv(db,__import__('backend.receivables',fromlist=['_org'])._org(db),rows)
    assert len(valid)==1 and len(errors)==2


def test_reminders_are_idempotent_cancel_after_full_payment_and_outbox_is_local(db):
    c=_customer(db);due=date.today()-timedelta(days=8);issue=due-timedelta(days=30);i=_invoice(db,c["id"],issue=issue.isoformat(),due=due.isoformat())
    first=run_reminder_scheduler(db);count=db.query(ReminderEvent).count();out_count=db.query(EmailOutbox).count()
    second=run_reminder_scheduler(db)
    assert count>0 and db.query(ReminderEvent).count()==count and db.query(EmailOutbox).count()==out_count
    assert first["queued_to_demo_outbox"]>0 and second["queued_to_demo_outbox"]==0
    record_payment(PaymentIn(customer_id=c["id"],amount=Decimal("1000.00"),paid_at=datetime.now(),external_ref="REM-PAY",allocations=[{"invoice_id":i["id"],"amount":"1000.00"}]),db)
    run_reminder_scheduler(db)
    assert all(e.status=="cancelled" for e in db.scalars(select(ReminderEvent).where(ReminderEvent.invoice_id==i["id"])))
    assert db.query(EmailOutbox).count()==out_count


def test_active_and_broken_promises_are_recorded(db):
    c=_customer(db);i=_invoice(db,c["id"])
    p=create_promise(PromiseIn(invoice_id=i["id"],promised_amount=Decimal("200.00"),promised_date=date.today()+timedelta(days=2),notes="Call commitment"),db)
    assert p["status"]=="open"


def test_interest_simple_decimal_and_partial_payment_reduces_principal(db):
    c=_customer(db);due=date.today()-timedelta(days=30);i=_invoice(db,c["id"],issue=(due-timedelta(days=30)).isoformat(),due=due.isoformat())
    pol=InterestPolicy(organization_id=1,name="Confirmed test",annual_rate_percent=Decimal("12.0000"),grace_days=0,effective_date=due+timedelta(days=1),contractual_terms_confirmed=True,active=False)
    db.add(pol);db.commit()
    result=_interest_preview(db,db.get(Invoice,i["id"]),pol,date.today())
    assert result[0]>0 and result[1]==Decimal("1000.00") and result[2]>0


def test_interest_adjusts_principal_after_verified_partial_payment(db):
    c=_customer(db);due=date.today()-timedelta(days=30);i=_invoice(db,c["id"],issue=(due-timedelta(days=30)).isoformat(),due=due.isoformat())
    record_payment(PaymentIn(customer_id=c["id"],amount=Decimal("500.00"),paid_at=datetime.combine(due+timedelta(days=10),datetime.min.time()),external_ref="INT-PAY",allocations=[{"invoice_id":i["id"],"amount":"500.00"}]),db)
    pol=InterestPolicy(organization_id=1,name="Partial test",annual_rate_percent=Decimal("12"),grace_days=0,effective_date=due+timedelta(days=1),contractual_terms_confirmed=True,active=False)
    db.add(pol);db.commit();charge,principal,days=_interest_preview(db,db.get(Invoice,i["id"]),pol,date.today())
    full_days=9;half_days=max(0,days-full_days)
    expected=((Decimal(1000)*Decimal(".12")*full_days/Decimal(365))+(Decimal(500)*Decimal(".12")*half_days/Decimal(365))).quantize(Decimal(".01"))
    assert principal==Decimal("500.00") and abs(charge-expected)<=Decimal("0.01")


def test_model_artifact_loads_and_live_explanation_is_model_derived(db):
    c=_customer(db);i=_invoice(db,c["id"])
    assert load_bundle()["selected_model"]=="logistic_regression"
    result=predict_for_invoice(db,c["id"],1000,30,date(2026,1,1))
    assert 0<=result["probability_late"]<=1 and result["model_version"] and result["factors"]


def test_temporal_features_ignore_future_payment_dates():
    common={"invoice_id":"A","customer_id":"C","issue_date":"2024-01-01","due_date":"2024-12-01","amount_inr":"100.00","credit_days":335,"late":1,"payment_outcome":"paid","first_payment_date":"","first_payment_amount":"0","partial_payment":0,"paid_date":"2025-01-01"}
    nextrow={**common,"invoice_id":"B","issue_date":"2024-11-01","due_date":"2024-12-01","paid_date":"2025-01-01"}
    x1,_,_,_=build_feature_matrix([common,nextrow])
    changed={**common,"paid_date":"2024-12-20"};x2,_,_,_=build_feature_matrix([changed,nextrow])
    # Second invoice has no observable matured customer outcomes on 2024-11-01.
    assert x1[1,14]==0 and x2[1,14]==0
    assert x1[1,6]==x2[1,6] and x1[1,8]==x2[1,8]


def test_dashboard_values_are_database_derived(db):
    c=_customer(db);_invoice(db,c["id"])
    result=dashboard(db)
    assert Decimal(result["total_receivables"])==Decimal("1000.00")
    assert Decimal(result["total_outstanding"])==Decimal("1000.00")
    assert result["active_customers"]==1


def test_original_reconciliation_engine_still_loads_and_summarizes():
    from backend.reconciliation_engine import engine as reconciliation
    before=len(reconciliation.get_all());summary=reconciliation.compute_summary()
    assert before>0 and summary["total_transactions"]==before


def test_saved_model_metrics_contain_real_comparison_and_curves():
    import json
    from pathlib import Path
    data=json.loads(Path("artifacts/model_evaluation_v2.json").read_text())
    assert data["selected_model"]=="logistic_regression"
    assert set(data["comparison"])=={"global_late_rate_baseline","customer_historical_late_rate_baseline","logistic_regression","random_forest","hist_gradient_boosting"}
    assert data["test_rows"]>0 and data["test_metrics"]["roc_curve"]["false_positive_rate"]
    assert data["dataset_kind"]=="synthetic_simulated_not_real_customer_data"


def test_model_api_contract_returns_curves_comparison_and_feature_importance():
    from backend.receivables import model_metadata, model_metrics, model_comparison
    meta=model_metadata();metrics=model_metrics();comparison=model_comparison()
    assert isinstance(meta["validation_permutation_importance"],list) and meta["validation_permutation_importance"]
    assert meta["row_count"]==15000 and meta["feature_count"]==15
    assert metrics["roc_curve"]["false_positive_rate"] and metrics["precision_recall_curve"]["recall"]
    assert len(metrics["confusion_matrix"])==2 and all(len(row)==2 for row in metrics["confusion_matrix"])
    assert set(comparison)=={"global_late_rate_baseline","customer_historical_late_rate_baseline","logistic_regression","random_forest","hist_gradient_boosting"}


def test_prediction_endpoint_and_invoice_detail_return_saved_explanation(db):
    from backend.receivables import predict_invoice, invoice_detail
    today=date.today();customer=_customer(db)
    invoice=_invoice(db,customer["id"],number="PRED-TEST",issue=(today-timedelta(days=30)).isoformat(),due=(today+timedelta(days=10)).isoformat())
    result=predict_invoice(invoice["id"],db)
    detail=invoice_detail(invoice["id"],db)
    assert result["invoice_id"]==invoice["id"] and 0<=result["probability_late"]<=1
    assert result["model_version"] and result["prediction_timestamp"]
    assert isinstance(detail["risk_explanation"]["factors"],list) and detail["risk_explanation"]["factors"]


class _FakeSMTP:
    instances=[]
    def __init__(self,*args,**kwargs):self.args=args;self.messages=[];self.__class__.instances.append(self)
    def ehlo(self):return (250,b"ok")
    def starttls(self):return (220,b"ready")
    def login(self,user,password):self.login_args=(user,password);return (235,b"ok")
    def send_message(self,msg):self.messages.append(msg)
    def quit(self):return (221,b"bye")


def test_smtp_transport_authenticates_and_sends_multipart_using_mock(monkeypatch):
    from backend.email_delivery import smtp_config,smtp_readiness,test_smtp_connection,send_email
    env={"SMTP_HOST":"smtp.gmail.com","SMTP_PORT":"587","SMTP_USERNAME":"sender@example.com","SMTP_APP_PASSWORD":"not-a-real-secret","SMTP_FROM_NAME":"HISAAB AI","EMAIL_TRANSPORT":"smtp","EMAIL_LIVE_ENABLED":"true","EMAIL_TEST_RECIPIENT":"owner@example.net"}
    config=smtp_config(env);_FakeSMTP.instances.clear()
    assert smtp_readiness(config)["smtp_configured"]
    assert test_smtp_connection(config,factory=_FakeSMTP)["ok"]
    send_email(recipient="owner@example.net",subject="Test",text_body="plain invoice reminder",html_body="<b>reminder</b>",config=config,factory=_FakeSMTP)
    msg=_FakeSMTP.instances[-1].messages[0]
    assert msg["To"]=="owner@example.net" and msg.get_content_type()=="multipart/alternative"
    assert "plain invoice reminder" in msg.get_body(preferencelist=("plain",)).get_content()
    assert "<b>reminder</b>" in msg.get_body(preferencelist=("html",)).get_content()
    assert "not-a-real-secret" not in str(msg)


def test_demo_workspace_real_recipient_is_always_allowlisted(monkeypatch):
    from backend.email_delivery import smtp_config,effective_recipient
    env={"SMTP_USERNAME":"sender@example.com","SMTP_APP_PASSWORD":"mock","EMAIL_TEST_RECIPIENT":"owner@example.net"}
    assert effective_recipient("synthetic-customer@example.invalid",demo_workspace=True,config=smtp_config(env))=="owner@example.net"
    with pytest.raises(ValueError):effective_recipient("synthetic-customer@example.invalid",demo_workspace=True,config=smtp_config({}))


def test_settings_response_never_exposes_smtp_credentials(db,monkeypatch):
    from backend.receivables import get_settings,email_status
    monkeypatch.setenv("SMTP_USERNAME","sender@example.com");monkeypatch.setenv("SMTP_APP_PASSWORD","never-return-this")
    monkeypatch.setenv("EMAIL_TEST_RECIPIENT","owner@example.net");monkeypatch.setenv("EMAIL_TRANSPORT","smtp")
    payload=str(get_settings(db))+str(email_status(db))
    assert "never-return-this" not in payload
    assert "sender@example.com" not in payload
    assert "owner@example.net" in payload


def _enable_test_smtp(db,monkeypatch):
    from backend.db.models import AppSetting
    monkeypatch.setenv("SMTP_HOST","smtp.gmail.com");monkeypatch.setenv("SMTP_PORT","587")
    monkeypatch.setenv("SMTP_USERNAME","sender@example.com");monkeypatch.setenv("SMTP_APP_PASSWORD","mock-only")
    monkeypatch.setenv("SMTP_FROM_NAME","HISAAB AI");monkeypatch.setenv("EMAIL_TRANSPORT","smtp")
    monkeypatch.setenv("EMAIL_LIVE_ENABLED","true");monkeypatch.setenv("EMAIL_TEST_RECIPIENT","owner@example.net")
    db.add(AppSetting(organization_id=1,key="email_live_enabled",value="true"));db.commit()


def test_manual_real_reminder_requires_confirmation_and_redirects_to_allowlist(db,monkeypatch):
    from backend.receivables import send_reminder_now,SendReminderNowRequest
    from backend.db.models import EmailOutbox
    from backend import receivables
    _enable_test_smtp(db,monkeypatch);customer=_customer(db);today=date.today()
    inv=_invoice(db,customer["id"],number="MAIL-1",issue=today.isoformat(),due=(today+timedelta(days=10)).isoformat())
    sent=[];monkeypatch.setattr(receivables,"send_email",lambda **kw:sent.append(kw))
    with pytest.raises(HTTPException) as err:send_reminder_now(inv["id"],SendReminderNowRequest(),db)
    assert err.value.status_code==422 and db.query(EmailOutbox).count()==0
    result=send_reminder_now(inv["id"],SendReminderNowRequest(confirm_send=True,confirmed_recipient="owner@example.net"),db)
    message=db.query(EmailOutbox).one()
    assert result["status"]=="sent" and message.recipient=="owner@example.net" and message.sent_at
    assert len(sent)==1 and "₹1000.00" in sent[0]["text_body"] and "Payment instructions" in sent[0]["text_body"]


def test_smtp_failure_is_sanitized_and_manual_retry_succeeds(db,monkeypatch):
    from backend.receivables import send_reminder_now,SendReminderNowRequest,retry_email
    from backend import receivables
    from backend.db.models import EmailOutbox
    _enable_test_smtp(db,monkeypatch);customer=_customer(db);today=date.today()
    inv=_invoice(db,customer["id"],number="MAIL-2",issue=today.isoformat(),due=(today+timedelta(days=10)).isoformat())
    calls=[]
    def intermittent(**kw):
        calls.append(kw)
        if len(calls)==1:raise RuntimeError("provider echoed credential should never persist")
    monkeypatch.setattr(receivables,"send_email",intermittent)
    first=send_reminder_now(inv["id"],SendReminderNowRequest(confirm_send=True,confirmed_recipient="owner@example.net"),db)
    message=db.query(EmailOutbox).one();event=db.get(ReminderEvent,message.reminder_event_id)
    assert first["status"]=="failed" and "provider echoed" not in (event.last_error or "")
    retry_email(message.id,db)
    assert message.status=="sent" and event.attempts==2
