import React, { useEffect, useState, useCallback } from 'react';
import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend
} from 'recharts';
import {
  FileSpreadsheet,
  FileText,
  Printer,
  PieChart as PieIcon,
  BarChart3,
  Scale,
  ShieldCheck,
  AlertTriangle,
} from 'lucide-react';

import { api, ApiError } from '../api/client';
import { AnalyticsResponse } from '../types';
import { formatINR } from '../utils/formatters';
import { useToast } from '../context/ToastContext';
import { useApp } from '../context/AppContext';

export const AnalyticsReports: React.FC = () => {
  const { dataRefreshKey } = useApp();
  const { addToast } = useToast();

  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getAnalytics();
      setAnalytics(data);
    } catch (err: any) {
      if (err instanceof ApiError) {
        setError(`Failed to load analytics (${err.status}): ${err.message}`);
      } else {
        setError(err.message || 'Error connecting to analytics engine.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData, dataRefreshKey]);

  // Export functions
  const handleExportCSV = async () => {
    try {
      const txRes = await api.getTransactions({ page: 1, page_size: 100 });
      const items = txRes.items;
      if (items.length === 0) {
        addToast('warning', 'No Records', 'No transactions found to export.');
        return;
      }

      const headers = ['ID', 'Reference', 'Order_ID', 'Amount', 'Currency', 'Gateway_Status', 'Bank_Status', 'Reconciliation_Status', 'Confidence_Score', 'Category', 'Customer', 'Updated_At'];
      const rows = items.map(t => [
        t.id,
        t.reference || '',
        t.order_id || '',
        t.amount,
        t.currency,
        t.gateway_status,
        t.bank_status,
        t.reconciliation_status,
        t.confidence_score,
        t.category,
        t.customer || '',
        t.updated_at
      ]);

      const csvContent = [headers.join(','), ...rows.map(r => r.map(c => `"${c}"`).join(','))].join('\n');
      const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `HISAAB_Reconciliation_Report_${new Date().toISOString().split('T')[0]}.csv`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      addToast('success', 'Export Complete', 'Reconciled dataset exported to CSV.');
    } catch (err: any) {
      addToast('error', 'Export Failed', err.message);
    }
  };

  const handleExportJSON = async () => {
    try {
      const txRes = await api.getTransactions({ page: 1, page_size: 100 });
      const blob = new Blob([JSON.stringify(txRes.items, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `HISAAB_Audit_Trail_${new Date().toISOString().split('T')[0]}.json`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      addToast('success', 'Export Complete', 'Discrepancy audit log exported to JSON.');
    } catch (err: any) {
      addToast('error', 'Export Failed', err.message);
    }
  };

  const handlePrint = () => {
    window.print();
  };

  if (loading && !analytics) {
    return (
      <div className="p-6 sm:p-10 space-y-6 animate-pulse max-w-[1600px] mx-auto">
        <div className="h-28 bg-[#111827] rounded-2xl border border-[#252D3B]" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
          {[1, 2, 3, 4].map(i => (
            <div key={i} className="h-32 bg-[#111827] rounded-2xl border border-[#252D3B]" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !analytics) {
    return (
      <div className="p-10 text-center space-y-4">
        <AlertTriangle className="w-8 h-8 text-[#EF4444] mx-auto" />
        <h2 className="text-base font-semibold text-[#F3F5FA]">Analytics Unavailable</h2>
        <p className="text-xs text-[#94A3B8]">{error}</p>
        <button
          onClick={loadData}
          className="px-4 py-2 rounded-xl bg-[#6485FF] text-white text-xs font-semibold"
        >
          Retry
        </button>
      </div>
    );
  }

  // Outcome data for Pie chart
  const outcomeData = [
    { name: 'Matched', value: analytics.status_breakdown['MATCHED'] || 0, color: '#10B981' },
    { name: 'Needs Review', value: analytics.status_breakdown['NEEDS_REVIEW'] || 0, color: '#F59E0B' },
    { name: 'Unmatched', value: analytics.status_breakdown['UNMATCHED'] || 0, color: '#EF4444' },
  ].filter(d => d.value > 0);

  // Discrepancy Category Data for Bar Chart
  const categoryData = Object.entries(analytics.discrepancy_amounts).map(([cat, amt]) => ({
    category:
      cat === 'FEE_DEDUCTION_MISMATCH' ? 'MDR Fee Variance' :
      cat === 'TIMING_MISMATCH' ? 'Timing Delta' :
      cat === 'REFERENCE_AMBIGUITY' ? 'Ref Ambiguity' :
      cat === 'MISSING_IN_BANK' ? 'Missing in Bank' : 'Direct Credit',
    amount: amt
  })).filter(d => d.amount > 0);

  // Rail Performance Data
  const railData = Object.entries(analytics.payment_method_breakdown).map(([rail, count]) => ({
    rail,
    count
  }));

  return (
    <div className="p-4 sm:p-8 space-y-8 max-w-[1600px] mx-auto">
      {/* Header & Export Toolbar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#F3F5FA] tracking-tight">
            Financial Analytics & Audit Intelligence
          </h1>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Objective metrics, score distribution curves, and discrepancy leakage reports.
          </p>
        </div>

        {/* Export Buttons */}
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={handleExportCSV}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-semibold text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-[#35D6B0]" />
            Export CSV
          </button>
          <button
            onClick={handleExportJSON}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-semibold text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <FileText className="w-3.5 h-3.5 text-[#6485FF]" />
            Audit Log JSON
          </button>
          <button
            onClick={handlePrint}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-semibold text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <Printer className="w-3.5 h-3.5 text-[#94A3B8]" />
            Print Summary
          </button>
        </div>
      </div>

      {/* Top High-Level Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] space-y-1">
          <span className="text-[11px] uppercase font-semibold text-[#94A3B8] tracking-wider">Gross Settlement Volume</span>
          <div className="text-2xl font-bold font-mono text-[#F3F5FA] pt-1">
            {formatINR(analytics.total_volume)}
          </div>
          <span className="text-[10px] text-[#64748B]">Audited across all payment channels</span>
        </div>

        <div className="p-5 rounded-2xl bg-[#111827] border border-[#10B981]/25 space-y-1">
          <span className="text-[11px] uppercase font-semibold text-[#34D399] tracking-wider">Reconciliation Success Rate</span>
          <div className="text-2xl font-bold font-mono text-[#10B981] pt-1">
            {analytics.match_rate}%
          </div>
          <span className="text-[10px] text-[#64748B]">Automated clearance without manual intervention</span>
        </div>

        <div className="p-5 rounded-2xl bg-[#111827] border border-[#F59E0B]/25 space-y-1">
          <span className="text-[11px] uppercase font-semibold text-[#FBBF24] tracking-wider">Review Required Records</span>
          <div className="text-2xl font-bold font-mono text-[#F59E0B] pt-1">
            {analytics.status_breakdown['NEEDS_REVIEW'] || 0}
          </div>
          <span className="text-[10px] text-[#64748B]">Fee deductions & settlement delays</span>
        </div>

        <div className="p-5 rounded-2xl bg-[#111827] border border-[#EF4444]/25 space-y-1">
          <span className="text-[11px] uppercase font-semibold text-[#F87171] tracking-wider">Unmatched Discrepancies</span>
          <div className="text-2xl font-bold font-mono text-[#EF4444] pt-1">
            {analytics.status_breakdown['UNMATCHED'] || 0}
          </div>
          <span className="text-[10px] text-[#64748B]">Missing gateway records or unrecorded bank credits</span>
        </div>
      </div>

      {/* Visual Analytics Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Reconciliation Status Distribution */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#F3F5FA]">Reconciliation Status Distribution</h2>
              <p className="text-xs text-[#94A3B8]">How transactions divide across matched vs review vs unmatched.</p>
            </div>
            <PieIcon className="w-4 h-4 text-[#6485FF]" />
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={outcomeData}
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {outcomeData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#111827',
                    borderColor: '#252D3B',
                    borderRadius: '0.75rem',
                    fontSize: '12px'
                  }}
                  itemStyle={{ color: '#F3F5FA' }}
                  formatter={(val: any, name: any) => [`${val} transactions`, name]}
                />
                <Legend
                  verticalAlign="bottom"
                  iconType="circle"
                  wrapperStyle={{ fontSize: '11px', paddingTop: '10px' }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Match Score Distribution (Histogram) */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#F3F5FA]">Match Confidence Score Distribution</h2>
              <p className="text-xs text-[#94A3B8]">Number of transactions within each multi-factor confidence bracket.</p>
            </div>
            <BarChart3 className="w-4 h-4 text-[#35D6B0]" />
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.score_distribution} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" vertical={false} />
                <XAxis
                  dataKey="bracket"
                  stroke="#64748B"
                  tick={{ fill: '#94A3B8', fontSize: 10, fontFamily: 'JetBrains Mono' }}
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
                    fontSize: '12px'
                  }}
                  itemStyle={{ color: '#F3F5FA' }}
                  formatter={(val: any) => [`${val} transactions`, 'Count']}
                />
                <Bar dataKey="count" fill="#6485FF" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 3: Discrepancy Amount Leakage by Category */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#F3F5FA]">At-Risk Capital by Discrepancy Category</h2>
              <p className="text-xs text-[#94A3B8]">Aggregate value (INR) locked in unresolved discrepancy states.</p>
            </div>
            <Scale className="w-4 h-4 text-[#F59E0B]" />
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData} layout="vertical" margin={{ top: 10, right: 20, left: 30, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" horizontal={false} />
                <XAxis
                  type="number"
                  stroke="#64748B"
                  tick={{ fill: '#94A3B8', fontSize: 10, fontFamily: 'JetBrains Mono' }}
                  axisLine={{ stroke: '#252D3B' }}
                  tickLine={false}
                  tickFormatter={(val) => `₹${(val / 1000).toFixed(0)}k`}
                />
                <YAxis
                  type="category"
                  dataKey="category"
                  stroke="#64748B"
                  tick={{ fill: '#94A3B8', fontSize: 11 }}
                  axisLine={{ stroke: '#252D3B' }}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#111827',
                    borderColor: '#252D3B',
                    borderRadius: '0.75rem',
                    fontSize: '12px'
                  }}
                  itemStyle={{ color: '#F3F5FA' }}
                  formatter={(val: any) => [formatINR(val), 'Volume']}
                />
                <Bar dataKey="amount" fill="#F59E0B" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 4: Volume by Payment Rail */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#F3F5FA]">Payment Rail Transaction Ingestion</h2>
              <p className="text-xs text-[#94A3B8]">Count of reconciled transactions processed by channel.</p>
            </div>
            <ShieldCheck className="w-4 h-4 text-[#35D6B0]" />
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={railData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" vertical={false} />
                <XAxis
                  dataKey="rail"
                  stroke="#64748B"
                  tick={{ fill: '#94A3B8', fontSize: 11 }}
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
                    fontSize: '12px'
                  }}
                  itemStyle={{ color: '#F3F5FA' }}
                  formatter={(val: any) => [`${val} txs`, 'Volume']}
                />
                <Bar dataKey="count" fill="#35D6B0" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
