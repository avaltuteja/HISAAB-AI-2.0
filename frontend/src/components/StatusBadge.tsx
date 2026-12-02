import React from 'react';
import { CheckCircle2, AlertTriangle, XCircle, Clock, ShieldCheck, Cpu } from 'lucide-react';
import { ReconciliationStatus } from '../types';

interface StatusBadgeProps {
  status: ReconciliationStatus | string;
  resolutionType?: string | null;
  size?: 'sm' | 'md';
  variant?: 'status' | 'engine';
  customLabel?: string;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  resolutionType,
  size = 'md',
  variant = 'status',
  customLabel
}) => {
  const norm = (status || '').toUpperCase();
  const resTypeNorm = (resolutionType || '').toUpperCase();
  const isSmall = size === 'sm';

  // Dedicated Engine Verdict variant to clearly differentiate algorithmic verdicts
  if (variant === 'engine') {
    if (norm === 'MATCHED') {
      return (
        <span className={`inline-flex items-center gap-1.5 font-semibold rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#10B981]/15 text-[#34D399] border border-[#10B981]/30 shadow-sm`}>
          <Cpu className={isSmall ? 'w-3 h-3 text-[#10B981]' : 'w-3.5 h-3.5 text-[#10B981]'} />
          <span>{customLabel || 'Engine: Matched'}</span>
        </span>
      );
    }
    if (norm === 'NEEDS_REVIEW' || norm === 'REVIEW') {
      return (
        <span className={`inline-flex items-center gap-1.5 font-semibold rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#F59E0B]/15 text-[#FBBF24] border border-[#F59E0B]/35 shadow-sm`}>
          <Cpu className={isSmall ? 'w-3 h-3 text-[#F59E0B]' : 'w-3.5 h-3.5 text-[#F59E0B]'} />
          <span>{customLabel || 'Engine: Needs Review'}</span>
        </span>
      );
    }
    if (norm === 'UNMATCHED') {
      return (
        <span className={`inline-flex items-center gap-1.5 font-semibold rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#EF4444]/15 text-[#F87171] border border-[#EF4444]/35 shadow-sm`}>
          <Cpu className={isSmall ? 'w-3 h-3 text-[#EF4444]' : 'w-3.5 h-3.5 text-[#EF4444]'} />
          <span>{customLabel || 'Engine: Unmatched'}</span>
        </span>
      );
    }
  }

  // Manual Auditor Resolution has explicit visual priority over generic matched
  if (resTypeNorm === 'MANUALLY_RESOLVED' || norm === 'MANUALLY_RESOLVED' || norm === 'AUDITOR_APPROVED') {
    return (
      <span className={`inline-flex items-center gap-1.5 font-semibold rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#35D6B0]/15 text-[#35D6B0] border border-[#35D6B0]/35 shadow-sm`}>
        <ShieldCheck className={isSmall ? 'w-3 h-3 text-[#35D6B0]' : 'w-3.5 h-3.5 text-[#35D6B0]'} />
        <span>{customLabel || 'Auditor Approved'}</span>
      </span>
    );
  }

  if (resTypeNorm === 'FLAGGED_MANUAL' || norm === 'FLAGGED_MANUAL') {
    return (
      <span className={`inline-flex items-center gap-1.5 font-semibold rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#F59E0B]/15 text-[#FBBF24] border border-[#F59E0B]/35 shadow-sm`}>
        <AlertTriangle className={isSmall ? 'w-3 h-3 text-[#F59E0B]' : 'w-3.5 h-3.5 text-[#F59E0B]'} />
        <span>{customLabel || 'Flagged by Auditor'}</span>
      </span>
    );
  }

  if (norm === 'MATCHED' || norm === 'CLEARED' || norm === 'CAPTURED' || norm === 'SETTLED') {
    return (
      <span className={`inline-flex items-center gap-1.5 font-medium rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} badge-matched`}>
        <CheckCircle2 className={isSmall ? 'w-3 h-3 text-[#10B981]' : 'w-3.5 h-3.5 text-[#10B981]'} />
        <span>{norm === 'MATCHED' ? 'Matched' : norm === 'CLEARED' ? 'Bank Cleared' : norm === 'CAPTURED' ? 'Captured' : 'Settled'}</span>
      </span>
    );
  }

  if (norm === 'NEEDS_REVIEW' || norm === 'PENDING' || norm === 'REVIEW') {
    return (
      <span className={`inline-flex items-center gap-1.5 font-medium rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} badge-review`}>
        <AlertTriangle className={isSmall ? 'w-3 h-3 text-[#F59E0B]' : 'w-3.5 h-3.5 text-[#F59E0B]'} />
        <span>Needs Review</span>
      </span>
    );
  }

  if (norm === 'UNMATCHED' || norm === 'FAILED' || norm === 'DISPUTED') {
    return (
      <span className={`inline-flex items-center gap-1.5 font-medium rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} badge-unmatched`}>
        <XCircle className={isSmall ? 'w-3 h-3 text-[#EF4444]' : 'w-3.5 h-3.5 text-[#EF4444]'} />
        <span>{norm === 'UNMATCHED' ? 'Unmatched' : norm === 'FAILED' ? 'Failed' : 'Disputed'}</span>
      </span>
    );
  }

  if (norm === 'UNRECORDED' || norm === 'MISSING') {
    return (
      <span className={`inline-flex items-center gap-1.5 font-medium rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#1E2533] text-[#94A3B8] border border-[#2B3547]`}>
        <Clock className={isSmall ? 'w-3 h-3 text-[#64748B]' : 'w-3.5 h-3.5 text-[#64748B]'} />
        <span>Unrecorded</span>
      </span>
    );
  }

  return (
    <span className={`inline-flex items-center gap-1.5 font-medium rounded-full ${isSmall ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'} bg-[#1E2533] text-[#94A3B8] border border-[#2B3547]`}>
      <span>{status}</span>
    </span>
  );
};
