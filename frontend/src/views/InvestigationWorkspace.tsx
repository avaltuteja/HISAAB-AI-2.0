import React, { useEffect, useState, useCallback } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  ShieldAlert,
  ShieldCheck,
  Building,
  User,
  CreditCard,
  Hash,
  Calendar,
  ChevronRight,
  ChevronLeft,
  Check,
  Info,
  Scale
} from 'lucide-react';

import { api, ApiError } from '../api/client';
import { Transaction, RuleDetail, AuditTrailEntry } from '../types';
import { formatINR, formatDateTime } from '../utils/formatters';
import { StatusBadge } from '../components/StatusBadge';
import { ConfidenceBar } from '../components/ConfidenceBar';
import { useApp } from '../context/AppContext';
import { useToast } from '../context/ToastContext';

export const InvestigationWorkspace: React.FC = () => {
  const {
    selectedTransactionId,
    setSelectedTransactionId,
    setActiveTab,
    dataRefreshKey,
    triggerDataRefresh
  } = useApp();
  const { addToast } = useToast();

  const [currentTx, setCurrentTx] = useState<Transaction | null>(null);
  const [allTransactions, setAllTransactions] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Auditor decision state
  const [decisionNotes, setDecisionNotes] = useState<string>('');
  const [submittingAction, setSubmittingAction] = useState<boolean>(false);

  // Load all transactions for switcher
  useEffect(() => {
    async function loadList() {
      try {
        const res = await api.getTransactions({ page: 1, page_size: 50, sort_by: 'updated_at', sort_order: 'desc' });
        setAllTransactions(res.items);
        // If no transaction selected, select the first one (or first with NEEDS_REVIEW)
        if (!selectedTransactionId && res.items.length > 0) {
          const reviewItem = res.items.find(i => i.reconciliation_status === 'NEEDS_REVIEW');
          setSelectedTransactionId(reviewItem ? reviewItem.id : res.items[0].id);
        }
      } catch (err: any) {
        console.error('Failed to load transaction list for investigation switcher', err);
      }
    }
    loadList();
  }, [selectedTransactionId, setSelectedTransactionId, dataRefreshKey]);

  // Load selected transaction detail
  const loadDetail = useCallback(async (txId: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getTransactionById(txId);
      setCurrentTx(data);
    } catch (err: any) {
      if (err instanceof ApiError) {
        setError(`Failed to load investigation record (${err.status}): ${err.message}`);
      } else {
        setError(err.message || 'Unable to connect to backend.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedTransactionId) {
      loadDetail(selectedTransactionId);
    }
  }, [selectedTransactionId, loadDetail, dataRefreshKey]);

  // Handle Auditor Resolution
  const handleAuditorAction = async (decision: 'RESOLVED' | 'FLAGGED' | 'FORCE_MATCH') => {
    if (!currentTx) return;
    setSubmittingAction(true);
    try {
      const note = decisionNotes.trim() || `Auditor confirmed action: ${decision}`;
      const updated = await api.resolveTransaction(currentTx.id, decision, note, 'Senior Reconciliation Auditor');
      setCurrentTx(updated);
      setDecisionNotes('');
      addToast(
        decision === 'RESOLVED' ? 'success' : 'warning',
        `Transaction ${decision === 'RESOLVED' ? 'Approved & Reconciled' : 'Flagged for Review'}`,
        `Audit trail updated for ${currentTx.reference || currentTx.id}.`
      );
      triggerDataRefresh();
    } catch (err: any) {
      addToast('error', 'Action Failed', err.message || 'Could not record auditor decision.');
    } finally {
      setSubmittingAction(false);
    }
  };

  // Navigate to previous/next transaction
  const handleNavigateNext = (direction: 1 | -1) => {
    if (!allTransactions.length || !selectedTransactionId) return;
    const currentIndex = allTransactions.findIndex(t => t.id === selectedTransactionId);
    if (currentIndex === -1) return;
    const nextIndex = (currentIndex + direction + allTransactions.length) % allTransactions.length;
    setSelectedTransactionId(allTransactions[nextIndex].id);
  };

  if (loading && !currentTx) {
    return (
      <div className="p-6 sm:p-10 space-y-6 animate-pulse max-w-[1600px] mx-auto">
        <div className="h-16 bg-[#111827] rounded-2xl border border-[#252D3B]" />
        <div className="h-44 bg-[#111827] rounded-2xl border border-[#252D3B]" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-80 bg-[#111827] rounded-2xl border border-[#252D3B]" />
          <div className="h-80 bg-[#111827] rounded-2xl border border-[#252D3B]" />
        </div>
      </div>
    );
  }

  if (error || !currentTx) {
    return (
      <div className="p-8 max-w-xl mx-auto my-20 text-center space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-[#EF4444]/15 border border-[#EF4444]/30 flex items-center justify-center mx-auto text-[#EF4444]">
          <ShieldAlert className="w-6 h-6" />
        </div>
        <h2 className="text-base font-semibold text-[#F3F5FA]">No Investigation Record Selected</h2>
        <p className="text-xs text-[#94A3B8]">{error || 'Please choose a transaction from the Explorer to inspect evidence.'}</p>
        <button
          onClick={() => setActiveTab('transactions')}
          className="px-4 py-2 rounded-xl bg-[#6485FF] text-white text-xs font-semibold hover:bg-[#5274EE] transition-all"
        >
          Go to Transaction Explorer
        </button>
      </div>
    );
  }

  const gtw = currentTx.gateway_record;
  const bnk = currentTx.bank_record;
  const amountDiff = (gtw?.amount !== undefined && bnk?.amount !== undefined)
    ? Math.abs(gtw.amount - bnk.amount)
    : null;

  // Extract auditor resolution event if present
  const manualResolution = currentTx.audit_trail?.slice().reverse().find(
    e => e.step.toUpperCase().includes('RESOLVED') || e.step.toUpperCase().includes('FORCE_MATCH') || e.step.toUpperCase().includes('FLAGGED')
  );
  return (
    <div className="p-4 sm:p-8 space-y-8 max-w-[1600px] mx-auto">
      {/* Top Bar: Selector, Quick Navigation & Status Summary */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-4 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg">
        {/* Transaction Switcher */}
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-xl bg-[#161F33] border border-[#2B3547] flex items-center justify-center text-[#6485FF] shrink-0">
            <Scale className="w-5 h-5" />
          </div>
          <div className="flex flex-col min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-[#94A3B8] uppercase tracking-wider">Investigating Record</span>
              <StatusBadge
                status={currentTx.original_engine_status || currentTx.reconciliation_status}
                variant="engine"
                size="sm"
              />
              {manualResolution && (
                <StatusBadge
                  status={currentTx.resolution_type || manualResolution.step}
                  size="sm"
                />
              )}
            </div>
            <div className="flex items-center gap-2 mt-0.5">
              <select
                value={currentTx.id}
                onChange={(e) => setSelectedTransactionId(e.target.value)}
                className="bg-[#0D111B] border border-[#252D3B] text-[#F3F5FA] text-xs font-mono font-medium rounded-lg px-2.5 py-1 focus:outline-none focus:border-[#6485FF]"
              >
                {allTransactions.map(t => {
                  const hasManual = t.resolution_type === 'MANUALLY_RESOLVED' || 
                    t.audit_trail?.some(e => e.step.toUpperCase().includes('RESOLVED') || e.step.toUpperCase().includes('FORCE_MATCH'));
                  return (
                    <option key={t.id} value={t.id}>
                      {t.id} — {t.reference || 'No Ref'} ({formatINR(t.amount)}) [{hasManual ? 'AUDITOR APPROVED' : t.reconciliation_status}]
                    </option>
                  );
                })}
              </select>
            </div>
          </div>
        </div>

        {/* Prev / Next Shortcuts */}
        <div className="flex items-center gap-2 self-end md:self-auto">
          <button
            onClick={() => handleNavigateNext(-1)}
            className="flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-medium text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <ChevronLeft className="w-4 h-4" /> Prev
          </button>
          <button
            onClick={() => handleNavigateNext(1)}
            className="flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-medium text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            Next <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Prominent Auditor Resolution & Approval Record Banner (Displayed when manual resolution exists) */}
      {manualResolution && (
        <div className="p-5 rounded-2xl bg-gradient-to-r from-[#111827] via-[#12222E] to-[#111827] border border-[#35D6B0]/40 shadow-xl space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-[#35D6B0]/15 border border-[#35D6B0]/30 flex items-center justify-center text-[#35D6B0] shrink-0">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold text-[#F3F5FA]">
                    {manualResolution.step.includes('RESOLVED') ? 'Auditor Approved & Reconciled' : 'Flagged for Secondary Review'}
                  </h3>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#35D6B0]/20 text-[#35D6B0] border border-[#35D6B0]/40 font-semibold">
                    Manual Resolution Override
                  </span>
                </div>
                <p className="text-[11px] text-[#94A3B8] mt-0.5">
                  Verified & Signed by <strong className="text-[#F3F5FA] font-medium">{manualResolution.actor}</strong> on {formatDateTime(manualResolution.timestamp)}
                </p>
              </div>
            </div>

            <div className="text-left sm:text-right font-mono text-xs">
              <span className="text-[10px] text-[#64748B] uppercase block">Original Engine Ingestion Verdict</span>
              <span className="text-[#FBBF24] font-semibold">NEEDS_REVIEW ({currentTx.confidence_score.toFixed(1)}/100)</span>
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#0D111B]/90 border border-[#1F2735] flex items-start gap-2.5 text-xs">
            <Info className="w-4 h-4 text-[#35D6B0] shrink-0 mt-0.5" />
            <div className="space-y-1">
              <span className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider block">Auditor Justification & Resolution Notes:</span>
              <p className="text-[#F3F5FA] italic font-medium leading-relaxed">
                "{manualResolution.details}"
              </p>
            </div>
          </div>
        </div>
      )}

      {/* 1. Transaction Summary & Multi-Factor Score Card */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
        {/* Core Financial Amount */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] space-y-2">
          <span className="text-[11px] uppercase font-semibold text-[#94A3B8] tracking-wider">Gross Discrepancy Baseline</span>
          <div className="text-2xl font-bold font-mono text-[#F3F5FA] pt-1">
            {formatINR(currentTx.amount)}
          </div>
          <p className="text-[11px] text-[#64748B] flex items-center justify-between pt-2 border-t border-[#1F2735]">
            <span>Category</span>
            <span className="font-mono text-[#F3F5FA] text-[11px] font-medium">{currentTx.category}</span>
          </p>
        </div>

        {/* Multi-Factor Calibrated Score */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] uppercase font-semibold text-[#94A3B8] tracking-wider">Engine Heuristic Score</span>
            <span className="text-[10px] font-mono text-[#6485FF]">Pre-Resolution</span>
          </div>
          <div className="pt-1">
            <ConfidenceBar score={currentTx.confidence_score} />
          </div>
          <p className="text-[10px] text-[#94A3B8] pt-2 border-t border-[#1F2735] leading-relaxed">
            Deterministic 4-rule weighted heuristic (Amount, UTR, Proximity, Rail). <strong>Not a statistical probability.</strong>
          </p>
        </div>

        {/* Gateway State */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] space-y-2">
          <span className="text-[11px] uppercase font-semibold text-[#94A3B8] tracking-wider">Payment Gateway State</span>
          <div className="pt-1 flex items-center gap-2">
            <StatusBadge status={currentTx.gateway_status} />
            <span className="font-mono text-xs text-[#94A3B8]">{currentTx.payment_method || 'UPI'}</span>
          </div>
          <p className="text-[11px] text-[#64748B] flex items-center justify-between pt-2 border-t border-[#1F2735]">
            <span>Customer</span>
            <span className="font-mono text-[#F3F5FA] truncate max-w-[130px]">{currentTx.customer || '—'}</span>
          </p>
        </div>

        {/* Bank Settlement State */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] space-y-2">
          <span className="text-[11px] uppercase font-semibold text-[#94A3B8] tracking-wider">Bank Statement State</span>
          <div className="pt-1 flex items-center gap-2">
            <StatusBadge status={currentTx.bank_status} />
            <span className="font-mono text-xs text-[#94A3B8]">HDFC Settlement</span>
          </div>
          <p className="text-[11px] text-[#64748B] flex items-center justify-between pt-2 border-t border-[#1F2735]">
            <span>Net Credited</span>
            <span className="font-mono text-[#34D399] font-medium">
              {bnk?.amount ? formatINR(bnk.amount) : 'Unrecorded'}
            </span>
          </p>
        </div>
      </div>

      {/* 2. Side-by-Side Evidence Comparison: Gateway Record vs Bank Record */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#F3F5FA] tracking-tight">
              Evidence Record Comparison
            </h2>
            <p className="text-xs text-[#94A3B8]">
              Side-by-side reconciliation comparison of the originating gateway payload vs bank statement line item.
            </p>
          </div>
          {amountDiff !== null && amountDiff > 0.01 && (
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30 text-xs font-mono text-[#FBBF24]">
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>Variance: {formatINR(amountDiff)}</span>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Left Panel: Gateway Record */}
          <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4 relative overflow-hidden">
            <div className="flex items-center justify-between pb-3 border-b border-[#252D3B]">
              <div className="flex items-center gap-2.5">
                <div className="w-7 h-7 rounded-lg bg-[#6485FF]/15 border border-[#6485FF]/30 flex items-center justify-center text-[#6485FF]">
                  <CreditCard className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-xs font-semibold text-[#F3F5FA]">Originating Gateway Record</h3>
                  <span className="text-[10px] text-[#94A3B8]">Razorpay / Cashfree Inflow</span>
                </div>
              </div>
              <StatusBadge status={currentTx.gateway_status} size="sm" />
            </div>

            {gtw ? (
              <div className="space-y-3 text-xs">
                {/* Field: Transaction ID */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8] flex items-center gap-1.5">
                    <Hash className="w-3.5 h-3.5 text-[#6485FF]" /> Gateway TX ID
                  </span>
                  <span className="font-mono text-[#F3F5FA] font-medium">{gtw.transaction_id || '—'}</span>
                </div>

                {/* Field: Order ID */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8]">Order ID</span>
                  <span className="font-mono text-[#F3F5FA]">{gtw.order_id || '—'}</span>
                </div>

                {/* Field: Gross Amount */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8]">Gross Amount</span>
                  <span className="font-mono text-base font-bold text-[#F3F5FA]">
                    {formatINR(gtw.amount)}
                  </span>
                </div>

                {/* Field: Fee & Tax Deductions */}
                <div className="grid grid-cols-2 gap-2">
                  <div className="p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                    <span className="text-[10px] text-[#64748B] block">Gateway MDR Fee</span>
                    <span className="font-mono text-xs text-[#F59E0B] font-medium">
                      {gtw.fee !== undefined ? formatINR(gtw.fee) : '—'}
                    </span>
                  </div>
                  <div className="p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                    <span className="text-[10px] text-[#64748B] block">GST on Fee (18%)</span>
                    <span className="font-mono text-xs text-[#F59E0B] font-medium">
                      {gtw.tax !== undefined ? formatINR(gtw.tax) : '—'}
                    </span>
                  </div>
                </div>

                {/* Field: Customer VPA */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8] flex items-center gap-1.5">
                    <User className="w-3.5 h-3.5 text-[#35D6B0]" /> Customer VPA / Handle
                  </span>
                  <span className="font-mono text-[#F3F5FA] truncate max-w-[200px]">{gtw.customer || '—'}</span>
                </div>

                {/* Field: Settlement Reference / UTR */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8]">Settlement UTR</span>
                  <span className="font-mono text-[#6485FF] font-semibold">{gtw.utr || '—'}</span>
                </div>

                {/* Field: Created Timestamp */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8] flex items-center gap-1.5">
                    <Calendar className="w-3.5 h-3.5 text-[#94A3B8]" /> Timestamp
                  </span>
                  <span className="font-mono text-[#94A3B8] text-[11px]">{formatDateTime(gtw.timestamp)}</span>
                </div>
              </div>
            ) : (
              <div className="py-12 text-center space-y-2 bg-[#0D111B]/60 rounded-xl border border-dashed border-[#EF4444]/40 p-4">
                <AlertTriangle className="w-6 h-6 text-[#EF4444] mx-auto" />
                <h4 className="text-xs font-semibold text-[#F3F5FA]">No Originating Gateway Record</h4>
                <p className="text-[11px] text-[#94A3B8] leading-relaxed">
                  This transaction originated as a direct bank deposit (NEFT / IMPS) without an associated checkout gateway payload.
                </p>
              </div>
            )}
          </div>

          {/* Right Panel: Bank Statement Record */}
          <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4 relative overflow-hidden">
            <div className="flex items-center justify-between pb-3 border-b border-[#252D3B]">
              <div className="flex items-center gap-2.5">
                <div className="w-7 h-7 rounded-lg bg-[#35D6B0]/15 border border-[#35D6B0]/30 flex items-center justify-center text-[#35D6B0]">
                  <Building className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-xs font-semibold text-[#F3F5FA]">Bank Statement Settlement</h3>
                  <span className="text-[10px] text-[#94A3B8]">HDFC Current Account Ledger</span>
                </div>
              </div>
              <StatusBadge status={currentTx.bank_status} size="sm" />
            </div>

            {bnk ? (
              <div className="space-y-3 text-xs">
                {/* Field: Bank Transaction ID */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8] flex items-center gap-1.5">
                    <Hash className="w-3.5 h-3.5 text-[#35D6B0]" /> Bank Internal Ref
                  </span>
                  <span className="font-mono text-[#F3F5FA] font-medium">{bnk.bank_tx_id || '—'}</span>
                </div>

                {/* Field: Narration */}
                <div className="p-2 rounded-xl bg-[#0D111B] border border-[#1F2735] space-y-1">
                  <span className="text-[10px] text-[#64748B] block">Bank Ledger Narration</span>
                  <span className="font-mono text-[11px] text-[#F3F5FA] break-all leading-tight block">
                    {bnk.narration || '—'}
                  </span>
                </div>

                {/* Field: Credited Amount */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8]">Net Credit Amount</span>
                  <span className="font-mono text-base font-bold text-[#34D399]">
                    {formatINR(bnk.amount)}
                  </span>
                </div>

                {/* Difference Callout if amounts differ */}
                {amountDiff !== null && amountDiff > 0.01 ? (
                  <div className="p-2 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30 flex items-center justify-between">
                    <span className="text-[11px] text-[#FBBF24] font-medium flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                      Amount Variance (Gateway Gross - Bank Net)
                    </span>
                    <span className="font-mono text-xs font-bold text-[#FBBF24]">
                      - {formatINR(amountDiff)}
                    </span>
                  </div>
                ) : (
                  <div className="p-2 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 flex items-center justify-between">
                    <span className="text-[11px] text-[#34D399] font-medium flex items-center gap-1">
                      <Check className="w-3.5 h-3.5 shrink-0" />
                      Amounts Align Exactly
                    </span>
                    <span className="font-mono text-xs font-bold text-[#34D399]">Δ ₹0.00</span>
                  </div>
                )}

                {/* Field: Extracted UTR */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8]">Parsed Statement UTR</span>
                  <span className="font-mono text-[#35D6B0] font-semibold">{bnk.reference_utr || '—'}</span>
                </div>

                {/* Field: Settlement Timestamp */}
                <div className="flex items-center justify-between p-2 rounded-xl bg-[#0D111B] border border-[#1F2735]">
                  <span className="text-[#94A3B8] flex items-center gap-1.5">
                    <Calendar className="w-3.5 h-3.5 text-[#94A3B8]" /> Cleared Timestamp
                  </span>
                  <span className="font-mono text-[#94A3B8] text-[11px]">{formatDateTime(bnk.timestamp)}</span>
                </div>
              </div>
            ) : (
              <div className="py-12 text-center space-y-2 bg-[#0D111B]/60 rounded-xl border border-dashed border-[#EF4444]/40 p-4">
                <AlertTriangle className="w-6 h-6 text-[#EF4444] mx-auto" />
                <h4 className="text-xs font-semibold text-[#F3F5FA]">Missing in Bank Statement</h4>
                <p className="text-[11px] text-[#94A3B8] leading-relaxed">
                  No corresponding credit found in HDFC statement. Possible settlement hold, gateway batch delay, or pending merchant payout.
                </p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 3. Matching Explanation & Multi-Factor Rule Evaluation Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Natural Language Explanation Derived from Rules (1 col) */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4 flex flex-col justify-between">
          <div className="space-y-3">
            <div>
              <div className="flex items-center gap-2 text-xs font-semibold text-[#6485FF] uppercase tracking-wider">
                <Info className="w-4 h-4" />
                <span>Original Engine Ingestion Rationale</span>
              </div>
              <h3 className="text-sm font-semibold text-[#F3F5FA] mt-1">
                Automated Heuristic Verdict
              </h3>
            </div>
            
            <div className="p-3.5 rounded-xl bg-[#0D111B] border border-[#252D3B] text-xs text-[#F3F5FA] leading-relaxed">
              "{currentTx.explanation}"
            </div>

            {manualResolution && (
              <div className="p-3 rounded-xl bg-[#35D6B0]/10 border border-[#35D6B0]/30 text-xs text-[#35D6B0] space-y-1">
                <div className="flex items-center gap-1.5 font-semibold">
                  <ShieldCheck className="w-3.5 h-3.5 text-[#35D6B0]" />
                  <span>Auditor Disposition Applied</span>
                </div>
                <p className="text-[11px] text-[#94A3B8] leading-tight">
                  Overridden by <strong className="text-[#F3F5FA]">{manualResolution.actor}</strong>: "{manualResolution.details}"
                </p>
              </div>
            )}
          </div>

          <div className="pt-3 border-t border-[#1F2735] text-[11px] text-[#94A3B8] space-y-1">
            <span className="font-semibold text-[#F3F5FA] block">Viva & Compliance Note:</span>
            <p>
              Original engine conclusions represent unedited ingestion results. Final status reflects authoritative human auditor approval.
            </p>
          </div>
        </div>

        {/* Right: Detailed Rule Matrix Breakdown (2 cols) */}
        <div className="lg:col-span-2 p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold text-[#F3F5FA] tracking-tight">
                Applicable Matching Rules & Factor Weights
              </h3>
              <p className="text-xs text-[#94A3B8]">
                Deterministic scoring matrix evaluating amount, UTR, time proximity, and channel.
              </p>
            </div>
            <span className="font-mono text-xs font-semibold px-2.5 py-1 rounded-full bg-[#161F33] text-[#F3F5FA] border border-[#252D3B]">
              Total: {currentTx.confidence_score.toFixed(1)} / 100
            </span>
          </div>

          <div className="space-y-3 pt-2">
            {currentTx.rule_breakdown ? (
              Object.entries(currentTx.rule_breakdown).map(([key, rule]: [string, RuleDetail]) => {
                const passed = rule.passed;
                const title =
                  key === 'amount_match' ? 'Rule 1: Amount & Fee Schedule Match' :
                  key === 'reference_match' ? 'Rule 2: UTR / Reference ID In Narration' :
                  key === 'timestamp_proximity' ? 'Rule 3: Timestamp Clearance Window' :
                  'Rule 4: Channel & Payment Rail Consistency';

                return (
                  <div
                    key={key}
                    className={`p-3.5 rounded-xl border transition-all ${
                      passed
                        ? 'bg-[#10B981]/5 border-[#10B981]/20'
                        : rule.score > 0
                        ? 'bg-[#F59E0B]/5 border-[#F59E0B]/20'
                        : 'bg-[#EF4444]/5 border-[#EF4444]/20'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        {passed ? (
                          <CheckCircle2 className="w-4 h-4 text-[#10B981]" />
                        ) : rule.score > 0 ? (
                          <AlertTriangle className="w-4 h-4 text-[#F59E0B]" />
                        ) : (
                          <XCircle className="w-4 h-4 text-[#EF4444]" />
                        )}
                        <span className="text-xs font-semibold text-[#F3F5FA]">{title}</span>
                      </div>
                      <span className="font-mono text-xs font-semibold text-[#F3F5FA]">
                        {rule.score} / {rule.max} pts
                      </span>
                    </div>
                    <p className="text-[11px] text-[#94A3B8] mt-1 pl-6">
                      {rule.detail}
                    </p>
                  </div>
                );
              })
            ) : (
              <div className="text-xs text-[#94A3B8]">No rule details available for this record.</div>
            )}
          </div>
        </div>
      </div>

      {/* 4. Evidence Trail & Immutable Audit Log */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Audit Trail History (2 cols) */}
        <div className="lg:col-span-2 p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold text-[#F3F5FA] tracking-tight">
                Structured Evidence Trail & Audit History
              </h3>
              <p className="text-xs text-[#94A3B8]">
                Tamper-evident record of pipeline ingestion, multi-factor analysis, and auditor actions.
              </p>
            </div>
            <span className="text-xs text-[#6485FF] font-mono">
              {currentTx.audit_trail?.length || 0} Events
            </span>
          </div>

          <div className="space-y-4 pt-2">
            {currentTx.audit_trail && currentTx.audit_trail.length > 0 ? (
              currentTx.audit_trail.map((entry: AuditTrailEntry, idx: number) => (
                <div key={idx} className="flex items-start gap-3 relative">
                  {/* Timeline connector dot */}
                  <div className="w-6 h-6 rounded-full bg-[#161F33] border border-[#2B3547] flex items-center justify-center shrink-0 mt-0.5 text-[#6485FF]">
                    <span className="text-[10px] font-mono font-bold">{idx + 1}</span>
                  </div>

                  <div className="flex-1 p-3 rounded-xl bg-[#0D111B] border border-[#1F2735] space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#F3F5FA]">{entry.step}</span>
                      <span className="text-[10px] font-mono text-[#64748B]">
                        {formatDateTime(entry.timestamp)}
                      </span>
                    </div>
                    <p className="text-xs text-[#94A3B8] leading-relaxed">
                      {entry.details}
                    </p>
                    <div className="text-[10px] text-[#6485FF] font-mono pt-1">
                      Actor: {entry.actor}
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <div className="text-xs text-[#94A3B8]">No audit history found.</div>
            )}
          </div>
        </div>

        {/* Right: Auditor Decision Action Panel (1 col) */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-[#35D6B0] uppercase tracking-wider">
              <ShieldCheck className="w-4 h-4" />
              <span>Auditor Decision Workspace</span>
            </div>
            <h3 className="text-base font-semibold text-[#F3F5FA] mt-1">
              Record Resolution
            </h3>
            <p className="text-xs text-[#94A3B8] mt-1">
              Provide justification notes to approve or flag this transaction for the audit log.
            </p>

            <div className="mt-4 space-y-2">
              <label className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider">
                Auditor Note / Justification
              </label>
              <textarea
                rows={3}
                value={decisionNotes}
                onChange={(e) => setDecisionNotes(e.target.value)}
                placeholder="e.g. Verified 2% MDR fee schedule with merchant agreement..."
                className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl p-3 text-xs text-[#F3F5FA] placeholder-[#64748B] focus:outline-none focus:border-[#6485FF] resize-none"
              />
            </div>
          </div>

          <div className="space-y-2 pt-4 border-t border-[#1F2735]">
            <button
              disabled={submittingAction}
              onClick={() => handleAuditorAction('RESOLVED')}
              className="w-full py-2.5 rounded-xl bg-[#10B981] hover:bg-[#0EA271] text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition-all shadow-md shadow-[#10B981]/20 disabled:opacity-50"
            >
              <Check className="w-4 h-4" />
              Approve & Mark Reconciled
            </button>

            <button
              disabled={submittingAction}
              onClick={() => handleAuditorAction('FLAGGED')}
              className="w-full py-2.5 rounded-xl bg-[#161F33] hover:bg-[#F59E0B]/20 text-[#FBBF24] border border-[#F59E0B]/30 text-xs font-semibold flex items-center justify-center gap-1.5 transition-all disabled:opacity-50"
            >
              <AlertTriangle className="w-4 h-4" />
              Flag for Secondary Review
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
