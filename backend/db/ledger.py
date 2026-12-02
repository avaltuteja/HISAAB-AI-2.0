"""Exact-decimal payment allocation rules for the receivables ledger."""
from decimal import Decimal
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import Invoice, Payment, PaymentAllocation


class AllocationError(ValueError):
    pass


def _allocated(session: Session, key: str, object_id: int) -> Decimal:
    amount = session.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(getattr(PaymentAllocation, key) == object_id, Payment.status == "settled"))
    return Decimal(str(amount or 0))


def allocate_payment(session: Session, *, payment_id: int, invoice_id: int, amount: Decimal) -> PaymentAllocation:
    """Allocate a settled payment without exceeding either invoice or payment value.

    Caller owns the transaction and should commit after this function returns.
    Allocation rows are immutable in normal use; reverse the source payment instead.
    """
    if isinstance(amount, float):
        raise AllocationError("Pass money as Decimal or a decimal string, not float")
    amount = Decimal(amount).quantize(Decimal("0.01"))
    if amount <= 0:
        raise AllocationError("Allocation amount must be positive")
    payment = session.get(Payment, payment_id)
    invoice = session.get(Invoice, invoice_id)
    if not payment or not invoice:
        raise AllocationError("Payment and invoice must exist")
    if payment.status != "settled":
        raise AllocationError("Only settled payments can be allocated")
    if payment.organization_id != invoice.organization_id or payment.customer_id != invoice.customer_id:
        raise AllocationError("Payment and invoice must belong to the same organization and customer")
    if invoice.lifecycle_status == "cancelled":
        raise AllocationError("Cancelled invoices cannot receive allocations")
    existing = session.scalar(select(PaymentAllocation.id).where(
        PaymentAllocation.payment_id == payment_id, PaymentAllocation.invoice_id == invoice_id
    ))
    if existing:
        raise AllocationError("This payment is already allocated to this invoice")
    if _allocated(session, "payment_id", payment_id) + amount > payment.amount:
        raise AllocationError("Allocation exceeds remaining payment amount")
    if _allocated(session, "invoice_id", invoice_id) + amount > invoice.amount:
        raise AllocationError("Allocation exceeds invoice outstanding balance")
    row = PaymentAllocation(payment_id=payment_id, invoice_id=invoice_id, amount=amount)
    session.add(row)
    session.flush()
    invoice.payment_status = "paid" if _allocated(session, "invoice_id", invoice_id) == invoice.amount else "partial"
    return row


def outstanding_balance(session: Session, invoice_id: int) -> Decimal:
    """Return exact outstanding INR, considering settled payment allocations only."""
    invoice = session.get(Invoice, invoice_id)
    if not invoice:
        raise AllocationError("Invoice does not exist")
    allocated = session.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .where(PaymentAllocation.invoice_id == invoice_id, Payment.status == "settled"))
    return max(Decimal("0.00"), invoice.amount - Decimal(str(allocated or 0)))


def refresh_invoice_status(session: Session, invoice: Invoice) -> None:
    """Refresh only the payment dimension; lifecycle/overdue/dispute remain independent."""
    settled = _allocated(session, "invoice_id", invoice.id)
    invoice.payment_status = "paid" if settled >= invoice.amount else ("partial" if settled > 0 else "unpaid")
