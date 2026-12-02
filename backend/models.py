"""
Pydantic data models for HISAAB AI Reconciliation Platform.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class RuleEvaluationDetail(BaseModel):
    score: float
    max: float
    passed: bool
    detail: str

class AuditTrailEntry(BaseModel):
    step: str
    timestamp: str
    actor: str
    details: str

class GatewayRecord(BaseModel):
    transaction_id: Optional[str] = None
    order_id: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = "INR"
    fee: Optional[float] = None
    tax: Optional[float] = None
    status: Optional[str] = None
    method: Optional[str] = None
    customer: Optional[str] = None
    utr: Optional[str] = None
    timestamp: Optional[str] = None

class BankRecord(BaseModel):
    bank_tx_id: Optional[str] = None
    reference_utr: Optional[str] = None
    narration: Optional[str] = None
    amount: Optional[float] = None
    status: Optional[str] = None
    timestamp: Optional[str] = None

class Transaction(BaseModel):
    id: str
    reference: Optional[str] = None
    order_id: Optional[str] = None
    amount: float
    currency: str = "INR"
    gateway_status: str
    bank_status: str
    reconciliation_status: str # "MATCHED" | "NEEDS_REVIEW" | "UNMATCHED"
    confidence_score: float
    category: str
    payment_method: Optional[str] = None
    customer: Optional[str] = None
    explanation: str
    updated_at: str
    resolution_type: Optional[str] = Field(
        default=None,
        description="AUTOMATED_MATCH | MANUALLY_RESOLVED | FLAGGED_MANUAL | UNRESOLVED"
    )
    original_engine_status: Optional[str] = Field(
        default=None,
        description="Original automated engine decision prior to manual auditor override: MATCHED | NEEDS_REVIEW | UNMATCHED"
    )
    gateway_record: Optional[GatewayRecord] = None
    bank_record: Optional[BankRecord] = None
    rule_breakdown: Optional[Dict[str, RuleEvaluationDetail]] = None
    audit_trail: Optional[List[AuditTrailEntry]] = None

class TransactionListResponse(BaseModel):
    items: List[Transaction]
    total: int
    page: int
    page_size: int
    total_pages: int

class ActivityPoint(BaseModel):
    time_bucket: str
    reconciled: int
    unresolved: int
    total_volume: float

class ReconciliationHealth(BaseModel):
    matched: int
    needs_review: int
    unmatched: int
    matched_percentage: float
    needs_review_percentage: float
    unmatched_percentage: float

class SummaryResponse(BaseModel):
    total_transactions: int
    total_amount: float
    matched_count: int
    matched_amount: float
    review_count: int
    review_amount: float
    unmatched_count: int
    unmatched_amount: float
    match_rate: float
    currency: str = "INR"
    health: ReconciliationHealth
    activity: List[ActivityPoint]

class AnalyticsResponse(BaseModel):
    total_volume: float
    match_rate: float
    status_breakdown: Dict[str, int]
    category_breakdown: Dict[str, int]
    payment_method_breakdown: Dict[str, int]
    score_distribution: List[Dict[str, Any]]
    discrepancy_amounts: Dict[str, float]

class ResolveRequest(BaseModel):
    decision: str = Field(..., description="RESOLVED | FLAGGED | FORCE_MATCH")
    notes: str
    reviewer: Optional[str] = "Auditor"

class ReconcileRunResponse(BaseModel):
    message: str
    total_processed: int
    matched_count: int
    review_count: int
    unmatched_count: int
    summary: SummaryResponse
