import React, { useState, useEffect, useCallback } from 'react';
import {
  Search,
  ArrowUpDown,
  RotateCcw,
  ExternalLink,
  ChevronLeft,
  ChevronRight,
  AlertCircle,
} from 'lucide-react';

import { api } from '../api/client';
import { Transaction, FilterParams } from '../types';
import { formatINR, formatDateTime } from '../utils/formatters';
import { StatusBadge } from '../components/StatusBadge';
import { ConfidenceBar } from '../components/ConfidenceBar';
import { useApp } from '../context/AppContext';

export const TransactionExplorer: React.FC = () => {
  const { openInvestigation, globalSearch, setGlobalSearch, dataRefreshKey } = useApp();

  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(10);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [gatewayStatusFilter, setGatewayStatusFilter] = useState<string>('ALL');
  const [bankStatusFilter, setBankStatusFilter] = useState<string>('ALL');
  const [minAmount, setMinAmount] = useState<string>('');
  const [maxAmount, setMaxAmount] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('updated_at');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc');

  const fetchList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params: FilterParams = {
        page,
        page_size: pageSize,
        search: globalSearch || undefined,
        status: statusFilter !== 'ALL' ? statusFilter : undefined,
        gateway_status: gatewayStatusFilter !== 'ALL' ? gatewayStatusFilter : undefined,
        bank_status: bankStatusFilter !== 'ALL' ? bankStatusFilter : undefined,
        min_amount: minAmount ? parseFloat(minAmount) : undefined,
        max_amount: maxAmount ? parseFloat(maxAmount) : undefined,
        sort_by: sortBy,
        sort_order: sortOrder
      };
      const res = await api.getTransactions(params);
      setTransactions(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch transactions');
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, globalSearch, statusFilter, gatewayStatusFilter, bankStatusFilter, minAmount, maxAmount, sortBy, sortOrder]);

  useEffect(() => {
    fetchList();
  }, [fetchList, dataRefreshKey]);

  // Reset page to 1 when filters change
  const handleFilterChange = (setter: (val: any) => void, val: any) => {
    setter(val);
    setPage(1);
  };

  const handleResetFilters = () => {
    setGlobalSearch('');
    setStatusFilter('ALL');
    setGatewayStatusFilter('ALL');
    setBankStatusFilter('ALL');
    setMinAmount('');
    setMaxAmount('');
    setSortBy('updated_at');
    setSortOrder('desc');
    setPage(1);
  };

  const handleSortToggle = (column: string) => {
    if (sortBy === column) {
      setSortOrder(prev => prev === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(column);
      setSortOrder('desc');
    }
    setPage(1);
  };

  return (
    <div className="p-4 sm:p-8 space-y-6 max-w-[1600px] mx-auto">
      {/* Header and Quick Stats */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#F3F5FA] tracking-tight">
            Transaction Ledger Explorer
          </h1>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Search, filter, and inspect payment gateway transactions vs bank settlement entries.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleResetFilters}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-medium text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset Filters
          </button>
        </div>
      </div>

      {/* Filter and Control Panel */}
      <div className="p-5 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg space-y-4">
        {/* Top Filter Row: Search & Status Pills */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          {/* Status Tabs */}
          <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-xl bg-[#0D111B] border border-[#252D3B] self-start">
            {[
              { id: 'ALL', label: 'All Records' },
              { id: 'MATCHED', label: 'Matched' },
              { id: 'NEEDS_REVIEW', label: 'Needs Review' },
              { id: 'UNMATCHED', label: 'Unmatched' },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => handleFilterChange(setStatusFilter, tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  statusFilter === tab.id
                    ? 'bg-[#161F33] text-[#F3F5FA] border border-[#303E57] shadow-sm font-semibold'
                    : 'text-[#94A3B8] hover:text-[#F3F5FA] border border-transparent'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Search Bar */}
          <div className="relative w-full lg:w-96">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#94A3B8]" />
            <input
              type="text"
              value={globalSearch}
              onChange={(e) => handleFilterChange(setGlobalSearch, e.target.value)}
              placeholder="Filter by ref, order ID, UTR, customer..."
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl pl-9 pr-8 py-2 text-xs text-[#F3F5FA] placeholder-[#64748B] focus:outline-none focus:border-[#6485FF] transition-all"
            />
            {globalSearch && (
              <button
                onClick={() => handleFilterChange(setGlobalSearch, '')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-[#94A3B8] hover:text-white"
              >
                ×
              </button>
            )}
          </div>
        </div>

        {/* Detailed Secondary Filters: Gateway State, Bank State, Amount Range */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3 pt-3 border-t border-[#1F2735] text-xs">
          {/* Gateway Status */}
          <div className="space-y-1">
            <label className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider">Gateway State</label>
            <select
              value={gatewayStatusFilter}
              onChange={(e) => handleFilterChange(setGatewayStatusFilter, e.target.value)}
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-3 py-1.5 text-xs text-[#F3F5FA] focus:outline-none focus:border-[#6485FF]"
            >
              <option value="ALL">All States</option>
              <option value="CAPTURED">Captured</option>
              <option value="FAILED">Failed</option>
              <option value="UNRECORDED">Unrecorded</option>
            </select>
          </div>

          {/* Bank Status */}
          <div className="space-y-1">
            <label className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider">Bank State</label>
            <select
              value={bankStatusFilter}
              onChange={(e) => handleFilterChange(setBankStatusFilter, e.target.value)}
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-3 py-1.5 text-xs text-[#F3F5FA] focus:outline-none focus:border-[#6485FF]"
            >
              <option value="ALL">All States</option>
              <option value="CLEARED">Cleared</option>
              <option value="SETTLED">Settled</option>
              <option value="UNRECORDED">Unrecorded</option>
            </select>
          </div>

          {/* Min Amount */}
          <div className="space-y-1">
            <label className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider">Min Amount (₹)</label>
            <input
              type="number"
              placeholder="0"
              value={minAmount}
              onChange={(e) => handleFilterChange(setMinAmount, e.target.value)}
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-3 py-1.5 text-xs text-[#F3F5FA] focus:outline-none focus:border-[#6485FF] font-mono"
            />
          </div>

          {/* Max Amount */}
          <div className="space-y-1">
            <label className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider">Max Amount (₹)</label>
            <input
              type="number"
              placeholder="Max"
              value={maxAmount}
              onChange={(e) => handleFilterChange(setMaxAmount, e.target.value)}
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-3 py-1.5 text-xs text-[#F3F5FA] focus:outline-none focus:border-[#6485FF] font-mono"
            />
          </div>

          {/* Sort Control */}
          <div className="space-y-1 col-span-2 sm:col-span-1">
            <label className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider">Sort Order</label>
            <div className="flex items-center gap-1">
              <select
                value={sortBy}
                onChange={(e) => handleFilterChange(setSortBy, e.target.value)}
                className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-2.5 py-1.5 text-xs text-[#F3F5FA] focus:outline-none focus:border-[#6485FF]"
              >
                <option value="updated_at">Date / Time</option>
                <option value="amount">Amount</option>
                <option value="confidence_score">Score</option>
              </select>
              <button
                onClick={() => setSortOrder(prev => prev === 'asc' ? 'desc' : 'asc')}
                className="p-1.5 bg-[#0D111B] border border-[#252D3B] rounded-xl text-[#94A3B8] hover:text-[#F3F5FA]"
                title="Toggle Sort Direction"
              >
                <ArrowUpDown className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Transaction Table */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-4">
        {loading ? (
          <div className="py-20 text-center space-y-3">
            <div className="w-8 h-8 rounded-full border-2 border-[#6485FF] border-t-transparent animate-spin mx-auto" />
            <p className="text-xs text-[#94A3B8]">Loading transactions from ledger...</p>
          </div>
        ) : error ? (
          <div className="py-12 text-center space-y-3">
            <AlertCircle className="w-8 h-8 text-[#EF4444] mx-auto" />
            <p className="text-xs text-[#EF4444]">{error}</p>
            <button
              onClick={fetchList}
              className="px-3.5 py-1.5 rounded-xl bg-[#161F33] text-xs text-[#F3F5FA] border border-[#252D3B]"
            >
              Retry
            </button>
          </div>
        ) : transactions.length === 0 ? (
          <div className="py-16 text-center space-y-3">
            <div className="w-12 h-12 rounded-xl bg-[#161F33] border border-[#252D3B] flex items-center justify-center text-[#94A3B8] mx-auto">
              <Search className="w-5 h-5" />
            </div>
            <h3 className="text-sm font-semibold text-[#F3F5FA]">No Transactions Match Your Filters</h3>
            <p className="text-xs text-[#94A3B8] max-w-sm mx-auto">
              Try clearing search terms or expanding the minimum and maximum amount range.
            </p>
            <button
              onClick={handleResetFilters}
              className="px-4 py-2 rounded-xl bg-[#6485FF] text-white text-xs font-semibold hover:bg-[#5274EE] transition-all"
            >
              Clear All Filters
            </button>
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-[#252D3B] text-[#94A3B8] uppercase tracking-wider text-[10px] font-semibold">
                    <th className="py-3 px-3">Transaction / Order</th>
                    <th className="py-3 px-3">Customer Identifier</th>
                    <th className="py-3 px-3">Rail / Method</th>
                    <th
                      onClick={() => handleSortToggle('amount')}
                      className="py-3 px-3 text-right cursor-pointer hover:text-[#F3F5FA] transition-colors"
                    >
                      <span className="inline-flex items-center gap-1">
                        Amount (INR)
                        <ArrowUpDown className="w-3 h-3" />
                      </span>
                    </th>
                    <th className="py-3 px-3">Gateway</th>
                    <th className="py-3 px-3">Bank State</th>
                    <th
                      onClick={() => handleSortToggle('confidence_score')}
                      className="py-3 px-3 min-w-[140px] cursor-pointer hover:text-[#F3F5FA] transition-colors"
                    >
                      <span className="inline-flex items-center gap-1">
                        Confidence
                        <ArrowUpDown className="w-3 h-3" />
                      </span>
                    </th>
                    <th className="py-3 px-3">Status</th>
                    <th
                      onClick={() => handleSortToggle('updated_at')}
                      className="py-3 px-3 cursor-pointer hover:text-[#F3F5FA] transition-colors"
                    >
                      <span className="inline-flex items-center gap-1">
                        Updated At
                        <ArrowUpDown className="w-3 h-3" />
                      </span>
                    </th>
                    <th className="py-3 px-3 text-right">Investigation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1F2735]">
                  {transactions.map((tx) => (
                    <tr
                      key={tx.id}
                      onClick={() => openInvestigation(tx.id)}
                      className="hover:bg-[#161F33]/70 transition-colors group cursor-pointer"
                    >
                      {/* ID & Reference */}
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

                      {/* Customer */}
                      <td className="py-3.5 px-3">
                        <span className="text-[#94A3B8] font-mono text-[11px] truncate max-w-[150px] block">
                          {tx.customer || '—'}
                        </span>
                      </td>

                      {/* Method */}
                      <td className="py-3.5 px-3">
                        <span className="px-2 py-0.5 rounded-md bg-[#161F33] text-[#94A3B8] border border-[#252D3B] text-[10px] font-mono">
                          {tx.payment_method || 'Direct'}
                        </span>
                      </td>

                      {/* Amount */}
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

                      {/* Confidence Score */}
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
                          Inspect <ExternalLink className="w-3 h-3" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Controls */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-4 border-t border-[#1F2735] text-xs text-[#94A3B8]">
              <div className="flex items-center gap-3">
                <span>
                  Showing <strong className="text-[#F3F5FA] font-mono">{transactions.length > 0 ? (page - 1) * pageSize + 1 : 0}</strong> to{' '}
                  <strong className="text-[#F3F5FA] font-mono">{Math.min(page * pageSize, total)}</strong> of{' '}
                  <strong className="text-[#F3F5FA] font-mono">{total}</strong> transactions
                </span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                  className="bg-[#0D111B] border border-[#252D3B] rounded-lg px-2 py-1 text-xs text-[#F3F5FA]"
                >
                  <option value={10}>10 / page</option>
                  <option value={25}>25 / page</option>
                  <option value={50}>50 / page</option>
                </select>
              </div>

              <div className="flex items-center gap-2">
                <button
                  disabled={page <= 1}
                  onClick={() => setPage(p => Math.max(1, p - 1))}
                  className="p-1.5 rounded-lg bg-[#161F33] border border-[#252D3B] text-[#94A3B8] hover:text-[#F3F5FA] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <span className="font-mono text-xs px-2">
                  Page <strong className="text-[#F3F5FA]">{page}</strong> of <strong className="text-[#F3F5FA]">{totalPages}</strong>
                </span>
                <button
                  disabled={page >= totalPages}
                  onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                  className="p-1.5 rounded-lg bg-[#161F33] border border-[#252D3B] text-[#94A3B8] hover:text-[#F3F5FA] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
};
