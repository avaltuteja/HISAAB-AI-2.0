"""
HISAAB AI - FastAPI Backend Service
Provides high-performance, deterministic payment reconciliation APIs.
"""

from fastapi import FastAPI, Query, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional, List
import io
import pandas as pd
import asyncio
from contextlib import asynccontextmanager
from sqlalchemy import select
from .db.database import init_db, SessionLocal
from .db.models import Organization
from .receivables import router as receivables_router, run_reminder_scheduler, deliver_queued_emails

MAX_RECONCILIATION_FILE_BYTES = 5 * 1024 * 1024


def initialize_workspace():
    init_db()
    db=SessionLocal()
    try:
        if not db.scalar(select(Organization).limit(1)):
            db.add(Organization(name="HISAAB AI Demo Workspace",timezone="Asia/Kolkata",currency="INR",default_credit_days=30,demo_workspace=True))
            db.commit()
    finally: db.close()


def _run_reminder_tick():
    db=SessionLocal()
    try:
        run_reminder_scheduler(db)
        deliver_queued_emails(db,limit=1)
    except Exception as exc:
        # Log exception class only; SMTP responses can contain customer data.
        print(f"Reminder scheduler error: {type(exc).__name__}")
    finally: db.close()


async def _reminder_loop():
    while True:
        await asyncio.sleep(60)
        await asyncio.to_thread(_run_reminder_tick)


@asynccontextmanager
async def lifespan(_app):
    initialize_workspace()
    scheduler=asyncio.create_task(_reminder_loop())
    yield
    scheduler.cancel()
    try: await scheduler
    except asyncio.CancelledError: pass

from .models import (
    SummaryResponse,
    Transaction,
    TransactionListResponse,
    AnalyticsResponse,
    ResolveRequest,
    ReconcileRunResponse
)
from .reconciliation_engine import engine

app = FastAPI(
    title="HISAAB AI 2.0 - Intelligent Receivables & Collection Automation",
    description="Receivables risk prediction, collection automation, and preserved payment reconciliation.",
    version="2.0.0", lifespan=lifespan
)

# CORS configuration for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(receivables_router)

@app.get("/api/health", tags=["System"])
def get_health():
    return {
        "status": "healthy",
        "service": "HISAAB AI Reconciliation Core",
        "engine_version": "2.4.0",
        "active_records": len(engine.get_all())
    }

@app.get("/api/summary", response_model=SummaryResponse, tags=["Dashboard"])
def get_summary():
    """
    Returns executive reconciliation KPIs:
    - Total transactions & volume
    - Matched vs Review vs Unmatched counts
    - Match rate %
    - Health breakdown
    - Time-series activity points from authentic transaction records
    """
    return engine.compute_summary()

@app.get("/api/transactions", response_model=TransactionListResponse, tags=["Transactions"])
def get_transactions(
    search: Optional[str] = Query(None, description="Search by ID, reference, order_id, customer, or narration"),
    status: Optional[str] = Query(None, description="Reconciliation status: ALL, MATCHED, NEEDS_REVIEW, UNMATCHED"),
    resolution_type: Optional[str] = Query(None, description="Resolution type filter: ALL, AUTOMATED_MATCH, MANUALLY_RESOLVED, FLAGGED_MANUAL, UNRESOLVED"),
    gateway_status: Optional[str] = Query(None, description="Gateway status filter: captured, failed, UNRECORDED"),
    bank_status: Optional[str] = Query(None, description="Bank status filter: CLEARED, SETTLED, UNRECORDED"),
    min_amount: Optional[float] = Query(None, description="Minimum transaction amount"),
    max_amount: Optional[float] = Query(None, description="Maximum transaction amount"),
    sort_by: Optional[str] = Query("updated_at", description="Field to sort by: updated_at, amount, confidence_score"),
    sort_order: Optional[str] = Query("desc", description="Sort order: asc, desc"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Page size")
):
    """
    Search, filter, sort, and paginate transactions.
    """
    records = engine.get_all()
    filtered = []

    # Handle parameters when called directly in Python tests vs FastAPI DI
    search_val = search if isinstance(search, str) else None
    status_val = status if isinstance(status, str) else None
    res_type_val = resolution_type if isinstance(resolution_type, str) else None
    gtw_status_val = gateway_status if isinstance(gateway_status, str) else None
    bank_status_val = bank_status if isinstance(bank_status, str) else None
    min_amt_val = min_amount if isinstance(min_amount, (int, float)) else None
    max_amt_val = max_amount if isinstance(max_amount, (int, float)) else None
    sort_by_val = sort_by if isinstance(sort_by, str) else "updated_at"
    sort_order_val = sort_order if isinstance(sort_order, str) else "desc"
    page_val = page if isinstance(page, int) else 1
    page_size_val = page_size if isinstance(page_size, int) else 10

    for item in records:
        # Search filter
        if search_val:
            q = search_val.lower().strip()
            item_id = str(item.get("id", "")).lower()
            ref = str(item.get("reference", "")).lower()
            ord_id = str(item.get("order_id", "")).lower()
            cust = str(item.get("customer", "")).lower()
            expl = str(item.get("explanation", "")).lower()
            if q not in item_id and q not in ref and q not in ord_id and q not in cust and q not in expl:
                continue

        # Status filter
        if status_val and status_val.upper() != "ALL":
            if item.get("reconciliation_status") != status_val.upper():
                continue

        # Resolution type filter
        if res_type_val and res_type_val.upper() != "ALL":
            if item.get("resolution_type", "").upper() != res_type_val.upper():
                continue

        # Gateway status filter
        if gtw_status_val and gtw_status_val.upper() != "ALL":
            if item.get("gateway_status", "").upper() != gtw_status_val.upper():
                continue

        # Bank status filter
        if bank_status_val and bank_status_val.upper() != "ALL":
            if item.get("bank_status", "").upper() != bank_status_val.upper():
                continue

        # Min amount
        amt = float(item.get("amount", 0.0))
        if min_amt_val is not None and amt < min_amt_val:
            continue

        # Max amount
        if max_amt_val is not None and amt > max_amt_val:
            continue

        filtered.append(item)

    # Sorting
    reverse = (sort_order_val.lower() == "desc")
    if sort_by_val == "amount":
        filtered.sort(key=lambda x: float(x.get("amount", 0.0)), reverse=reverse)
    elif sort_by_val == "confidence_score":
        filtered.sort(key=lambda x: float(x.get("confidence_score", 0.0)), reverse=reverse)
    else: # updated_at default
        filtered.sort(key=lambda x: str(x.get("updated_at", "")), reverse=reverse)

    total = len(filtered)
    total_pages = max(1, (total + page_size_val - 1) // page_size_val)
    start_idx = (page_val - 1) * page_size_val
    end_idx = start_idx + page_size_val
    page_items = filtered[start_idx:end_idx]

    return {
        "items": page_items,
        "total": total,
        "page": page_val,
        "page_size": page_size_val,
        "total_pages": total_pages
    }

@app.get("/api/transactions/{tx_id}", response_model=Transaction, tags=["Transactions"])
def get_transaction_detail(tx_id: str):
    """
    Returns full investigation data for a single transaction:
    - Side-by-side gateway & bank records
    - Multi-factor rule breakdown
    - Natural language explanation
    - Immutable audit trail
    """
    tx = engine.get_by_id(tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail=f"Transaction with ID '{tx_id}' not found.")
    return tx

@app.post("/api/transactions/{tx_id}/resolve", response_model=Transaction, tags=["Investigation"])
@app.patch("/api/transactions/{tx_id}/resolve", response_model=Transaction, tags=["Investigation"])
def resolve_transaction(tx_id: str, payload: ResolveRequest):
    """
    Auditor manual action to resolve, flag, or force-match an investigated transaction.
    Appends an immutable entry to the transaction's audit trail.
    """
    tx = engine.resolve_transaction(
        tx_id=tx_id,
        decision=payload.decision,
        notes=payload.notes,
        reviewer=payload.reviewer or "Auditor"
    )
    if not tx:
        raise HTTPException(status_code=404, detail=f"Transaction with ID '{tx_id}' not found.")
    return tx

@app.get("/api/analytics", response_model=AnalyticsResponse, tags=["Analytics"])
def get_analytics():
    """
    Returns aggregated discrepancy statistics, score distribution,
    and payment method performance breakdown.
    """
    return engine.compute_analytics()

@app.post("/api/reconcile", response_model=ReconcileRunResponse, tags=["Reconciliation"])
async def run_reconciliation(
    gateway_file: Optional[UploadFile] = File(None),
    bank_file: Optional[UploadFile] = File(None)
):
    """
    Upload Gateway CSV and Bank Statement CSV to execute live reconciliation.
    If files are omitted, re-runs reconciliation against the baseline dataset.
    """
    if gateway_file and bank_file:
        try:
            gtw_content = await gateway_file.read()
            bank_content = await bank_file.read()
            if len(gtw_content)>MAX_RECONCILIATION_FILE_BYTES or len(bank_content)>MAX_RECONCILIATION_FILE_BYTES:
                raise HTTPException(status_code=413,detail="Each reconciliation CSV must be 5 MB or smaller.")
            df_gtw = pd.read_csv(io.BytesIO(gtw_content))
            df_bank = pd.read_csv(io.BytesIO(bank_content))
            
            # Validate required columns
            required_gtw = ["amount", "status"]
            required_bank = ["credit_amount"]
            
            for col in required_gtw:
                if col not in df_gtw.columns:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Gateway CSV missing required column: '{col}'. Expected at least {required_gtw}."
                    )
            for col in required_bank:
                if col not in df_bank.columns:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Bank statement CSV missing required column: '{col}'. Expected at least {required_bank}."
                    )
                    
            engine.reconcile_dataframes(df_gtw, df_bank)
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error parsing CSV files: {str(e)}")
    else:
        # Re-trigger engine with existing loaded records
        engine.load_data()

    summary = engine.compute_summary()
    return {
        "message": "Reconciliation engine completed processing successfully.",
        "total_processed": summary["total_transactions"],
        "matched_count": summary["matched_count"],
        "review_count": summary["review_count"],
        "unmatched_count": summary["unmatched_count"],
        "summary": summary
    }

@app.post("/api/reconciliation/reset", tags=["System"])
def reset_seed_data():
    """
    Resets the database back to clean baseline seed data.
    """
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from data.generate_seed_data import generate_datasets
    generate_datasets()
    engine.load_data()
    return {"message": "Database reset to original baseline successfully."}
