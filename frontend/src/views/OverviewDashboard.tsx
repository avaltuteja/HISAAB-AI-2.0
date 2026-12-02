import React, { useEffect, useState, useCallback } from 'react';
import {
  ArrowUpRight,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  FileText,
  RefreshCw,
  Sparkles,
  ExternalLink,
  ChevronRight,
  Zap
} from 'lucide-react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';

import { api, ApiError } from '../api/client';
import { SummaryResponse, Transaction } from '../types';
import { formatINR, formatNumber, formatDateTime } from '../utils/formatters';
import { StatusBadge } from '../components/StatusBadge';
import { ConfidenceBar } from '../components/ConfidenceBar';
import { useApp } from '../context/AppContext';

export const OverviewDashboard: React.FC = () => {
  const { setActiveTab, openInvestigation, dataRefreshKey } = useApp();

  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [recentTransactions, setRecentTransactions] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumData, txData] = await Promise.all([
        api.getSummary(),
        api.getTransactions({ page: 1, page_size: 7, sort_by: 'updated_at', sort_order: 'desc' })
      ]);
      setSummary(sumData);
      setRecentTransactions(txData.items);
    } catch (err: any) {
      if (err instanceof ApiError) {
        setError(`API Error (${err.status}): ${err.message}`);
      } else {
        setError(err.message || 'Unable to connect to reconciliation backend at http://127.0.0.1:8000.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData, dataRefreshKey]);

  if (loading && !summary) {
    return (
      <div className="p-6 sm:p-10 space-y-8 animate-pulse">
        {/* Skeleton Header */}
        <div className="h-28 bg-[#111827] rounded-2xl border border-[#252D3B]" />
        {/* Skeleton KPIs */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
          {[1, 2, 3, 4].map(i => (
            <div key={i} className="h-36 bg-[#111827] rounded-2xl border border-[#252D3B]" />
          ))}
        </div>
        {/* Skeleton Chart & Health */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 h-80 bg-[#111827] rounded-2xl border border-[#252D3B]" />
          <div className="h-80 bg-[#111827] rounded-2xl border border-[#252D3B]" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 sm:p-10 flex flex-col items-center justify-center min-h-[60vh]">
        <div className="max-w-lg w-full p-8 rounded-2xl bg-[#111827] border border-[#EF4444]/40 shadow-2xl text-center space-y-4">
          <div className="w-12 h-12 rounded-xl bg-[#EF4444]/15 border border-[#EF4444]/30 flex items-center justify-center mx-auto text-[#EF4444]">
            <XCircle className="w-6 h-6" />
          </div>
          <h2 className="text-lg font-semibold text-[#F3F5FA]">Backend Connection Offline</h2>
          <p className="text-xs text-[#94A3B8] leading-relaxed">
            {error}
          </p>
          <div className="pt-2 flex justify-center gap-3">
            <button
              onClick={loadData}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-[#6485FF] hover:bg-[#5274EE] text-white text-xs font-semibold transition-all"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Retry Connection
            </button>
            <button
              onClick={() => setActiveTab('settings')}
              className="px-4 py-2 rounded-xl bg-[#161F33] text-[#94A3B8] hover:text-[#F3F5FA] text-xs font-medium border border-[#252D3B]"
            >
              Check Settings
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (!summary) return null;

  return (
    <div className="p-4 sm:p-8 space-y-8 max-w-[1600px] mx-auto">
      {/* 1. Page Introduction Banner (Hero Statement) */}
      <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-[#0F172A] via-[#111A2E] to-[#0D1527] border border-[#252D3B] p-6 sm:p-8 shadow-xl">
        <div className="absolute top-0 right-0 w-96 h-96 bg-[#6485FF]/5 rounded-full blur-3xl pointer-events-none" />
        <div className="relative z-10 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-[#6485FF]/10 border border-[#6485FF]/20 text-[11px] font-semibold text-[#6485FF]">
              <Sparkles className="w-3 h-3" />
              <span>Multi-Factor Payment Reconciliation Core</span>
            </div>
            <h1 className="text-2xl sm:text-3xl lg:text-4xl font-bold tracking-tight text-[#F3F5FA] leading-tight">
              Financial clarity, without the guesswork.
            </h1>
            <p className="text-xs sm:text-sm text-[#94A3B8] leading-relaxed">
              Monitor transactions, resolve discrepancies, and understand every reconciliation decision.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="px-3.5 py-2 rounded-xl bg-[#161F33]/80 border border-[#28354A] text-xs text-[#94A3B8] flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-[#10B981] animate-pulse" />
              <span>Active Cycle: <strong className="text-[#F3F5FA]">T+1 Settlement</strong></span>
            </div>
            <button
              onClick={() => setActiveTab('reconciliation')}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#6485FF] hover:bg-[#5274EE] text-white text-xs font-semibold shadow-lg shadow-[#6485FF]/25 hover:shadow-[#6485FF]/40 transition-all cursor-pointer"
            >
              <Zap className="w-3.5 h-3.5 fill-white" />
              Run Reconciliation
            </button>
          </div>
        </div>
      </div>

      {/* 2. KPI Section: Four Carefully Balanced Metric Panels */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        {/* KPI 1: Total Transactions */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] hover:border-[#38455A] transition-all shadow-md group">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#94A3B8] tracking-wide">Total Transactions</span>
            <div className="w-8 h-8 rounded-lg bg-[#161F33] border border-[#252D3B] flex items-center justify-center text-[#6485FF] group-hover:scale-105 transition-transform">
              <FileText className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl sm:text-3xl font-bold text-[#F3F5FA] font-mono tracking-tight">
              {formatNumber(summary.total_transactions)}
            </div>
            <div className="mt-1 flex items-baseline justify-between text-xs">
              <span className="text-[#94A3B8]">Gross Volume</span>
              <span className="font-mono text-[#F3F5FA] font-medium">{formatINR(summary.total_amount)}</span>
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-[#1F2735] text-[11px] text-[#64748B] flex items-center justify-between">
            <span>Settlement Cycle</span>
            <span className="text-[#94A3B8] font-mono">100% Ingested</span>
          </div>
        </div>

        {/* KPI 2: Successfully Matched */}
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#10B981]/25 hover:border-[#10B981]/50 transition-all shadow-md group">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#34D399] tracking-wide">Successfully Matched</span>
            <div className="w-8 h-8 rounded-lg bg-[#10B981]/10 border border-[#10B981]/30 flex items-center justify-center text-[#10B981] group-hover:scale-105 transition-transform">
              <CheckCircle2 className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl sm:text-3xl font-bold text-[#F3F5FA] font-mono tracking-tight flex items-baseline gap-2">
              <span>{formatNumber(summary.matched_count)}</span>
              <span className="text-xs font-normal text-[#10B981]">
                ({summary.match_rate}%)
              </span>
            </div>
            <div className="mt-1 flex items-baseline justify-between text-xs">
              <span className="text-[#94A3B8]">Reconciled Value</span>
              <span className="font-mono text-[#34D399] font-medium">{formatINR(summary.matched_amount)}</span>
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-[#1F2735] text-[11px] text-[#64748B] flex items-center justify-between">
            <span>Ledger Clearance</span>
            <span className="text-[#34D399] font-mono">UTR Verified</span>
          </div>
        </div>

        {/* KPI 3: Requires Investigation */}
        <div
          onClick={() => setActiveTab('investigations')}
          className="p-5 rounded-2xl bg-[#111827] border border-[#F59E0B]/25 hover:border-[#F59E0B]/50 transition-all shadow-md group cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#FBBF24] tracking-wide">Requires Investigation</span>
            <div className="w-8 h-8 rounded-lg bg-[#F59E0B]/10 border border-[#F59E0B]/30 flex items-center justify-center text-[#F59E0B] group-hover:scale-105 transition-transform">
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl sm:text-3xl font-bold text-[#F3F5FA] font-mono tracking-tight flex items-baseline gap-2">
              <span>{formatNumber(summary.review_count)}</span>
              <span className="text-xs font-normal text-[#FBBF24]">
                ({summary.health.needs_review_percentage}%)
              </span>
            </div>
            <div className="mt-1 flex items-baseline justify-between text-xs">
              <span className="text-[#94A3B8]">Flagged Volume</span>
              <span className="font-mono text-[#FBBF24] font-medium">{formatINR(summary.review_amount)}</span>
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-[#1F2735] text-[11px] text-[#64748B] flex items-center justify-between group-hover:text-[#FBBF24] transition-colors">
            <span>MDR & Timing Delays</span>
            <span className="flex items-center gap-1 text-[#FBBF24]">Inspect <ChevronRight className="w-3 h-3" /></span>
          </div>
        </div>

        {/* KPI 4: Unmatched Transactions */}
        <div
          onClick={() => setActiveTab('transactions')}
          className="p-5 rounded-2xl bg-[#111827] border border-[#EF4444]/25 hover:border-[#EF4444]/50 transition-all shadow-md group cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#F87171] tracking-wide">Unmatched Records</span>
            <div className="w-8 h-8 rounded-lg bg-[#EF4444]/10 border border-[#EF4444]/30 flex items-center justify-center text-[#EF4444] group-hover:scale-105 transition-transform">
              <XCircle className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-3">
            <div className="text-2xl sm:text-3xl font-bold text-[#F3F5FA] font-mono tracking-tight flex items-baseline gap-2">
              <span>{formatNumber(summary.unmatched_count)}</span>
              <span className="text-xs font-normal text-[#F87171]">
                ({summary.health.unmatched_percentage}%)
              </span>
            </div>
            <div className="mt-1 flex items-baseline justify-between text-xs">
              <span className="text-[#94A3B8]">At-Risk Capital</span>
              <span className="font-mono text-[#F87171] font-medium">{formatINR(summary.unmatched_amount)}</span>
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-[#1F2735] text-[11px] text-[#64748B] flex items-center justify-between group-hover:text-[#F87171] transition-colors">
            <span>Missing Gateway/Bank</span>
            <span className="flex items-center gap-1 text-[#F87171]">Resolve <ChevronRight className="w-3 h-3" /></span>
          </div>
        </div>
      </div>

      {/* 3. Reconciliation Activity Chart & Reconciliation Health */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Reconciliation Activity Time-Series (2 cols) */}
        <div className="lg:col-span-2 p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[#F3F5FA] tracking-tight">
                Reconciliation Activity & Ingestion Timeline
              </h2>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Hourly transaction clearance vs unresolved discrepancies from actual ledger records.
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs font-medium">
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-[#6485FF]" />
                <span className="text-[#94A3B8]">Reconciled</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-[#F59E0B]" />
                <span className="text-[#94A3B8]">Unresolved / Discrepant</span>
              </div>
            </div>
          </div>

          <div className="h-72 w-full pt-4">
            {summary.activity && summary.activity.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={summary.activity} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="reconciledGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6485FF" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#6485FF" stopOpacity={0.0} />
                    </linearGradient>
                    <linearGradient id="unresolvedGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#F59E0B" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#F59E0B" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" vertical={false} />
                  <XAxis
                    dataKey="time_bucket"
                    stroke="#64748B"
                    tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'JetBrains Mono' }}
                    axisLine={{ stroke: '#252D3B' }}
                    tickLine={false}
                  />
                  <YAxis
                    stroke="#64748B"
                    tick={{ fill: '#94A3B8', fontSize: 11, fontFamily: 'JetBrains Mono' }}
                    axisLine={{ stroke: '#252D3B' }}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#111827',
                      borderColor: '#252D3B',
                      borderRadius: '0.75rem',
                      boxShadow: '0 10px 25px -5px rgba(0, 0, 0, 0.5)',
                      padding: '12px'
                    }}
                    labelStyle={{ color: '#F3F5FA', fontWeight: 600, fontSize: '12px', marginBottom: '6px' }}
                    itemStyle={{ fontSize: '12px', padding: '2px 0' }}
                    formatter={(value: any, name: any) => [
                      `${value} txs`,
                      name === 'reconciled' ? 'Reconciled' : 'Unresolved'
                    ]}
                  />
                  <Area
                    type="monotone"
                    dataKey="reconciled"
                    name="reconciled"
                    stroke="#6485FF"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#reconciledGrad)"
                  />
                  <Area
                    type="monotone"
                    dataKey="unresolved"
                    name="unresolved"
                    stroke="#F59E0B"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#unresolvedGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-[#94A3B8]">
                No activity points recorded for this window.
              </div>
            )}
          </div>
        </div>

        {/* Right: Reconciliation Health (1 col) */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-[#F3F5FA] tracking-tight">
                Reconciliation Health
              </h2>
              <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-[#161F33] text-[#35D6B0] border border-[#35D6B0]/30">
                Live Status
              </span>
            </div>
            <p className="text-xs text-[#94A3B8] mt-1">
              Distribution of transactions across matching certainty brackets.
            </p>
          </div>

          {/* Segmented Visual Bar */}
          <div className="space-y-3">
            <div className="flex items-baseline justify-between text-xs font-mono">
              <span className="text-[#94A3B8]">Overall Match Rate</span>
              <span className="text-lg font-bold text-[#34D399]">{summary.match_rate}%</span>
            </div>

            {/* Segmented Bar */}
            <div className="w-full h-3 rounded-full bg-[#1F2735] overflow-hidden flex">
              <div
                style={{ width: `${summary.health.matched_percentage}%` }}
                className="h-full bg-[#10B981] transition-all duration-500"
                title={`Matched: ${summary.health.matched_percentage}%`}
              />
              <div
                style={{ width: `${summary.health.needs_review_percentage}%` }}
                className="h-full bg-[#F59E0B] transition-all duration-500"
                title={`Needs Review: ${summary.health.needs_review_percentage}%`}
              />
              <div
                style={{ width: `${summary.health.unmatched_percentage}%` }}
                className="h-full bg-[#EF4444] transition-all duration-500"
                title={`Unmatched: ${summary.health.unmatched_percentage}%`}
              />
            </div>
          </div>

          {/* Detailed Counts & Labels */}
          <div className="space-y-3 pt-2 border-t border-[#1F2735]">
            <div className="flex items-center justify-between text-xs p-2 rounded-xl bg-[#161F33]/50">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-[#10B981]" />
                <span className="text-[#F3F5FA] font-medium">Auto-Reconciled</span>
              </div>
              <div className="flex items-center gap-2 font-mono">
                <span className="text-[#34D399] font-semibold">{summary.matched_count}</span>
                <span className="text-[#64748B]">({summary.health.matched_percentage}%)</span>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs p-2 rounded-xl bg-[#161F33]/50">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B]" />
                <span className="text-[#F3F5FA] font-medium">Discrepancy / Review</span>
              </div>
              <div className="flex items-center gap-2 font-mono">
                <span className="text-[#FBBF24] font-semibold">{summary.review_count}</span>
                <span className="text-[#64748B]">({summary.health.needs_review_percentage}%)</span>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs p-2 rounded-xl bg-[#161F33]/50">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444]" />
                <span className="text-[#F3F5FA] font-medium">Unsettled / Missing</span>
              </div>
              <div className="flex items-center gap-2 font-mono">
                <span className="text-[#F87171] font-semibold">{summary.unmatched_count}</span>
                <span className="text-[#64748B]">({summary.health.unmatched_percentage}%)</span>
              </div>
            </div>
          </div>

          <button
            onClick={() => setActiveTab('analytics')}
            className="w-full py-2.5 rounded-xl bg-[#161F33] hover:bg-[#1C2740] border border-[#2B3952] text-xs font-semibold text-[#6485FF] flex items-center justify-center gap-1.5 transition-all"
          >
            Deep Analytics & Score Calibration <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 4. Recent Investigations Table */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[#F3F5FA] tracking-tight">
              Recent Transactions & Reconciliation Status
            </h2>
            <p className="text-xs text-[#94A3B8] mt-0.5">
              Inspected records across Razorpay/Cashfree gateway transactions and HDFC bank statement.
            </p>
          </div>
          <button
            onClick={() => setActiveTab('transactions')}
            className="text-xs text-[#6485FF] hover:underline font-semibold flex items-center gap-1 self-start sm:self-auto"
          >
            Explore All {summary.total_transactions} Transactions <ChevronRight className="w-4 h-4" />
          </button>
        </div>

        {/* Table Container */}
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#252D3B] text-[#94A3B8] uppercase tracking-wider text-[10px] font-semibold">
                <th className="py-3 px-3">Transaction Reference</th>
                <th className="py-3 px-3 text-right">Amount (INR)</th>
                <th className="py-3 px-3">Gateway</th>
                <th className="py-3 px-3">Bank State</th>
                <th className="py-3 px-3 min-w-[130px]">Match Confidence</th>
                <th className="py-3 px-3">Status</th>
                <th className="py-3 px-3">Last Updated</th>
                <th className="py-3 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2735]">
              {recentTransactions.map((tx) => (
                <tr
                  key={tx.id}
                  onClick={() => openInvestigation(tx.id)}
                  className="hover:bg-[#161F33]/70 transition-colors group cursor-pointer"
                >
                  {/* Reference & Order */}
                  <td className="py-3.5 px-3">
                    <div className="flex flex-col">
                      <span className="font-mono font-medium text-[#F3F5FA] group-hover:text-[#6485FF] transition-colors">
                        {tx.reference || tx.id}
                      </span>
                      <span className="text-[10px] text-[#64748B] font-mono">
                        {tx.order_id || tx.id}
                      </span>
                    </div>
                  </td>

                  {/* Amount (Right-aligned, tabular monospace) */}
                  <td className="py-3.5 px-3 text-right font-mono font-semibold text-[#F3F5FA]">
                    {formatINR(tx.amount)}
                  </td>

                  {/* Gateway Status */}
                  <td className="py-3.5 px-3">
                    <StatusBadge status={tx.gateway_status} size="sm" />
                  </td>

                  {/* Bank Status */}
                  <td className="py-3.5 px-3">
                    <StatusBadge status={tx.bank_status} size="sm" />
                  </td>

                  {/* Match Confidence */}
                  <td className="py-3.5 px-3">
                    <ConfidenceBar score={tx.confidence_score} />
                  </td>

                  {/* Reconciliation Status */}
                  <td className="py-3.5 px-3">
                    <StatusBadge
                      status={tx.reconciliation_status}
                      resolutionType={tx.resolution_type}
                      size="sm"
                    />
                  </td>

                  {/* Timestamp */}
                  <td className="py-3.5 px-3 text-[#94A3B8] font-mono text-[11px] whitespace-nowrap">
                    {formatDateTime(tx.updated_at)}
                  </td>

                  {/* Action */}
                  <td className="py-3.5 px-3 text-right">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        openInvestigation(tx.id);
                      }}
                      className="px-2.5 py-1 rounded-lg bg-[#161F33] hover:bg-[#6485FF] text-[#94A3B8] hover:text-white border border-[#2B3547] hover:border-[#6485FF] text-[11px] font-semibold transition-all inline-flex items-center gap-1"
                    >
                      Investigate <ExternalLink className="w-3 h-3" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
