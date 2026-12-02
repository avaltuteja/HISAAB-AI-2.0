"""Compact multi-tenant receivables schema. Amounts are stored as exact Numeric INR."""
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index,
                        Integer, Numeric, String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    gstin: Mapped[str | None] = mapped_column(String(15), unique=True)
    timezone: Mapped[str] = mapped_column(String(80), default="Asia/Kolkata", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    default_credit_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    business_email: Mapped[str | None] = mapped_column(String(320))
    business_phone: Mapped[str | None] = mapped_column(String(30))
    demo_workspace: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("organization_id", "email"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(40), default="operator", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("organization_id", "external_ref"), CheckConstraint("credit_days >= 0",name="ck_customer_credit_days"), CheckConstraint("credit_limit IS NULL OR credit_limit > 0",name="ck_customer_credit_limit"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    external_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(30))
    gstin: Mapped[str | None] = mapped_column(String(15))
    company_name: Mapped[str | None] = mapped_column(String(200))
    billing_address: Mapped[str | None] = mapped_column(Text)
    credit_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number"),
        CheckConstraint("amount > 0", name="ck_invoice_positive_amount"),
        CheckConstraint("currency = 'INR'", name="ck_invoice_currency_mvp"),
        CheckConstraint("lifecycle_status IN ('draft','issued','cancelled')", name="ck_invoice_lifecycle"),
        CheckConstraint("payment_status IN ('unpaid','partial','paid')", name="ck_invoice_payment_status"),
        CheckConstraint("overdue_status IN ('current','overdue')", name="ck_invoice_overdue_status"),
        CheckConstraint("dispute_status IN ('none','open','resolved')", name="ck_invoice_dispute_status"),
        CheckConstraint("due_date >= issue_date",name="ck_invoice_due_after_issue"),
        Index("ix_invoice_customer_due", "customer_id", "due_date"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    invoice_number: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(String(20), default="issued", nullable=False)  # draft/issued/cancelled
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid", nullable=False)  # derived unpaid/partial/paid
    overdue_status: Mapped[str] = mapped_column(String(20), default="current", nullable=False)  # current/overdue
    dispute_status: Mapped[str] = mapped_column(String(20), default="none", nullable=False)  # none/open/resolved
    reconciliation_reference: Mapped[str | None] = mapped_column(String(120), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="invoice")

    @property
    def allocated_amount(self) -> Decimal:
        return sum((a.amount for a in self.allocations if a.payment and a.payment.status == "settled"), Decimal("0.00"))

    @property
    def outstanding_amount(self) -> Decimal:
        return max(Decimal("0.00"), self.amount - self.allocated_amount)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("organization_id", "external_ref"), CheckConstraint("amount > 0", name="ck_payment_positive_amount"), CheckConstraint("status IN ('pending','settled','failed','reversed')", name="ck_payment_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    external_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="settled", nullable=False)  # pending/settled/failed/reversed
    method: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    allocations: Mapped[list["PaymentAllocation"]] = relationship(back_populates="payment")


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (
        UniqueConstraint("payment_id", "invoice_id"),
        CheckConstraint("amount > 0", name="ck_allocation_positive_amount"),
        Index("ix_allocation_invoice", "invoice_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment: Mapped[Payment] = relationship(back_populates="allocations")
    invoice: Mapped[Invoice] = relationship(back_populates="allocations")


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    dataset_kind: Mapped[str] = mapped_column(String(40), nullable=False)  # synthetic/verified_historical
    metrics_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RiskPrediction(Base):
    __tablename__ = "risk_predictions"
    __table_args__ = (Index("ix_prediction_invoice_created", "invoice_id", "created_at"), CheckConstraint("probability_late >= 0 AND probability_late <= 1",name="ck_prediction_probability"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    probability_late: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    predicted_days_late: Mapped[int | None] = mapped_column(Integer)
    explanation_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ReminderPolicy(Base):
    __tablename__ = "reminder_policies"
    __table_args__ = (UniqueConstraint("organization_id", "name"), CheckConstraint("days_from_due BETWEEN -30 AND 365",name="ck_reminder_offset"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    days_from_due: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    template_subject: Mapped[str] = mapped_column(String(250), default="Payment reminder for invoice {{invoice_number}}", nullable=False)
    template_body: Mapped[str] = mapped_column(Text, default="Dear {{customer_name}}, invoice {{invoice_number}} for {{outstanding_amount}} was due {{due_date}}. Please let us know if you need a copy or have any questions.", nullable=False)


class ReminderEvent(Base):
    __tablename__ = "reminder_events"
    __table_args__ = (UniqueConstraint("invoice_id", "policy_id", "scheduled_for"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("reminder_policies.id", ondelete="SET NULL"))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="scheduled", nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    subject: Mapped[str | None] = mapped_column(String(250))
    rendered_body: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)


class InterestPolicy(Base):
    __tablename__ = "interest_policies"
    __table_args__ = (CheckConstraint("annual_rate_percent > 0 AND annual_rate_percent <= 100",name="ck_interest_rate"), CheckConstraint("grace_days >= 0",name="ck_interest_grace"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    annual_rate_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False)
    grace_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    contractual_terms_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class InterestAccrualRecord(Base):
    __tablename__ = "interest_accrual_records"
    __table_args__ = (UniqueConstraint("invoice_id", "period_start", "period_end"), CheckConstraint("amount >= 0", name="ck_interest_nonnegative"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("interest_policies.id", ondelete="RESTRICT"))
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    principal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="preview", nullable=False)
    audit_note: Mapped[str | None] = mapped_column(Text)


class PromiseToPay(Base):
    __tablename__ = "promise_to_pay"
    __table_args__ = (Index("ix_ptp_invoice_promised", "invoice_id", "promised_date"), CheckConstraint("promised_amount > 0",name="ck_promise_amount"), CheckConstraint("status IN ('open','fulfilled','broken','rescheduled','cancelled')",name="ck_promise_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    promised_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    promised_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"
    __table_args__ = (UniqueConstraint("reminder_event_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    reminder_event_id: Mapped[int] = mapped_column(ForeignKey("reminder_events.id", ondelete="CASCADE"), nullable=False)
    recipient: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(250), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    html_body: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)


class AppSetting(Base):
    __tablename__ = "app_settings"
    __table_args__ = (UniqueConstraint("organization_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(120), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class ReconciliationReference(Base):
    __tablename__ = "reconciliation_references"
    __table_args__ = (UniqueConstraint("organization_id","source_system", "source_reference"), CheckConstraint("invoice_id IS NOT NULL OR payment_id IS NOT NULL",name="ck_reconciliation_target"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"), index=True)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id", ondelete="SET NULL"), index=True)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(160), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity_created", "entity_type", "entity_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
