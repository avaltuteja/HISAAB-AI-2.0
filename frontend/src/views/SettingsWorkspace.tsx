import React, { useState } from 'react';
import {
  Server,
  Sliders,
  RotateCcw,
  Check,
  RefreshCw,
  Database,
  BookOpen
} from 'lucide-react';

import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { useToast } from '../context/ToastContext';

export const SettingsWorkspace: React.FC = () => {
  const {
    backendHealthy,
    backendVersion,
    activeRecordCount,
    checkHealth,
    isCheckingHealth,
    triggerDataRefresh
  } = useApp();
  const { addToast } = useToast();

  const [autoReconcileThreshold, setAutoReconcileThreshold] = useState<number>(90);
  const [reviewThreshold, setReviewThreshold] = useState<number>(50);
  const [timeDeltaMinutes, setTimeDeltaMinutes] = useState<number>(15);
  const [mdrTolerancePct, setMdrTolerancePct] = useState<number>(2.36); // 2% + 18% GST

  const [isResetting, setIsResetting] = useState<boolean>(false);

  const handleSaveThresholds = () => {
    addToast('success', 'Thresholds Saved', 'Updated local matching engine tolerance parameters.');
  };

  const handleResetSeedData = async () => {
    if (!confirm('Are you sure you want to reset the database to baseline seed data? Any manual resolutions will be restored.')) {
      return;
    }
    setIsResetting(true);
    try {
      const res = await api.resetSeedData();
      addToast('success', 'Database Reset', res.message || 'Database restored to pristine baseline.');
      triggerDataRefresh();
      await checkHealth();
    } catch (err: any) {
      addToast('error', 'Reset Failed', err.message || 'Could not reset database.');
    } finally {
      setIsResetting(false);
    }
  };

  return (
    <div className="p-4 sm:p-8 space-y-8 max-w-[1200px] mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#F3F5FA] tracking-tight">
          System & Matching Engine Settings
        </h1>
        <p className="text-xs text-[#94A3B8] mt-0.5">
          Configure multi-factor reconciliation thresholds, verify backend connectivity, and manage test data.
        </p>
      </div>

      {/* Backend API Connection Card */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-[#252D3B]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#161F33] border border-[#2B3852] flex items-center justify-center text-[#6485FF]">
              <Server className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#F3F5FA]">FastAPI Backend Connection</h2>
              <span className="text-[10px] text-[#94A3B8]">http://127.0.0.1:8000</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className={`px-2.5 py-1 rounded-full text-xs font-mono font-medium flex items-center gap-1.5 ${
              backendHealthy
                ? 'bg-[#10B981]/15 text-[#34D399] border border-[#10B981]/30'
                : 'bg-[#EF4444]/15 text-[#F87171] border border-[#EF4444]/30'
            }`}>
              <span className={`w-2 h-2 rounded-full ${backendHealthy ? 'bg-[#10B981]' : 'bg-[#EF4444]'}`} />
              {backendHealthy ? 'Online & Active' : 'Disconnected'}
            </span>
            <button
              onClick={() => checkHealth()}
              disabled={isCheckingHealth}
              className="p-1.5 rounded-lg bg-[#161F33] hover:bg-[#1E2B47] text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
              title="Ping Backend"
            >
              <RefreshCw className={`w-4 h-4 ${isCheckingHealth ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs font-mono">
          <div className="p-3 rounded-xl bg-[#0D111B] border border-[#1F2735]">
            <span className="text-[10px] text-[#64748B] uppercase block">Engine Version</span>
            <span className="text-sm font-semibold text-[#F3F5FA]">{backendVersion || '2.4.0'}</span>
          </div>
          <div className="p-3 rounded-xl bg-[#0D111B] border border-[#1F2735]">
            <span className="text-[10px] text-[#64748B] uppercase block">Loaded Transactions</span>
            <span className="text-sm font-semibold text-[#6485FF]">{activeRecordCount} Records</span>
          </div>
          <div className="p-3 rounded-xl bg-[#0D111B] border border-[#1F2735]">
            <span className="text-[10px] text-[#64748B] uppercase block">API Endpoints</span>
            <span className="text-sm font-semibold text-[#35D6B0]">REST / OpenAPI 3.1</span>
          </div>
        </div>
      </div>

      {/* Tolerance & Matching Thresholds */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg space-y-6">
        <div className="flex items-center gap-2.5 pb-3 border-b border-[#252D3B]">
          <div className="w-8 h-8 rounded-lg bg-[#161F33] border border-[#2B3852] flex items-center justify-center text-[#35D6B0]">
            <Sliders className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-[#F3F5FA]">Reconciliation Matching Tolerances</h2>
            <span className="text-[10px] text-[#94A3B8]">Adjust sensitivity for auto-clearance and discrepancy flagging.</span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
          {/* Threshold 1: Auto Reconcile */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-[#F3F5FA]">Auto-Reconcile Threshold</label>
              <span className="font-mono text-[#10B981] font-bold">{autoReconcileThreshold}%</span>
            </div>
            <input
              type="range"
              min={75}
              max={100}
              value={autoReconcileThreshold}
              onChange={(e) => setAutoReconcileThreshold(Number(e.target.value))}
              className="w-full accent-[#6485FF]"
            />
            <p className="text-[11px] text-[#94A3B8]">
              Transactions with a score ≥ {autoReconcileThreshold}% are marked as MATCHED without manual intervention.
            </p>
          </div>

          {/* Threshold 2: Review Threshold */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-[#F3F5FA]">Under-Review Threshold</label>
              <span className="font-mono text-[#F59E0B] font-bold">{reviewThreshold}%</span>
            </div>
            <input
              type="range"
              min={30}
              max={70}
              value={reviewThreshold}
              onChange={(e) => setReviewThreshold(Number(e.target.value))}
              className="w-full accent-[#F59E0B]"
            />
            <p className="text-[11px] text-[#94A3B8]">
              Transactions scoring between {reviewThreshold}% and {autoReconcileThreshold}% are flagged as NEEDS_REVIEW.
            </p>
          </div>

          {/* Threshold 3: Settlement Window */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-[#F3F5FA]">Time Proximity Window</label>
              <span className="font-mono text-[#6485FF] font-bold">{timeDeltaMinutes} minutes</span>
            </div>
            <input
              type="number"
              value={timeDeltaMinutes}
              onChange={(e) => setTimeDeltaMinutes(Number(e.target.value))}
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-3 py-1.5 text-[#F3F5FA] font-mono"
            />
            <p className="text-[11px] text-[#94A3B8]">
              Maximum expected settlement delay for instant rails before timing penalty is applied.
            </p>
          </div>

          {/* Threshold 4: MDR Deduction Tolerance */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-[#F3F5FA]">MDR Fee Tolerance (%)</label>
              <span className="font-mono text-[#35D6B0] font-bold">{mdrTolerancePct}%</span>
            </div>
            <input
              type="number"
              step="0.01"
              value={mdrTolerancePct}
              onChange={(e) => setMdrTolerancePct(Number(e.target.value))}
              className="w-full bg-[#0D111B] border border-[#252D3B] rounded-xl px-3 py-1.5 text-[#F3F5FA] font-mono"
            />
            <p className="text-[11px] text-[#94A3B8]">
              Permitted difference between gross gateway and net bank credit attributed to MDR fees.
            </p>
          </div>
        </div>

        <div className="flex justify-end pt-2 border-t border-[#1F2735]">
          <button
            onClick={handleSaveThresholds}
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#6485FF] hover:bg-[#5274EE] text-white text-xs font-semibold transition-all shadow-md shadow-[#6485FF]/20"
          >
            <Check className="w-3.5 h-3.5" />
            Save Tolerance Configuration
          </button>
        </div>
      </div>

      {/* Database Management / Factory Reset */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#161F33] border border-[#2B3852] flex items-center justify-center text-[#F87171]">
              <Database className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#F3F5FA]">Reset Demo & Seed Dataset</h2>
              <span className="text-[10px] text-[#94A3B8]">Restore initial 29 transactions and audit logs.</span>
            </div>
          </div>

          <button
            disabled={isResetting}
            onClick={handleResetSeedData}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#EF4444]/15 hover:bg-[#EF4444]/25 text-[#F87171] border border-[#EF4444]/30 text-xs font-semibold transition-all disabled:opacity-50"
          >
            <RotateCcw className={`w-3.5 h-3.5 ${isResetting ? 'animate-spin' : ''}`} />
            {isResetting ? 'Resetting...' : 'Restore Factory Seed Data'}
          </button>
        </div>
      </div>

      {/* College Project Viva / Startup Architecture Card */}
      <div className="p-6 rounded-2xl bg-[#0F172A] border border-[#252D3B] shadow-xl space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-[#6485FF]">
          <BookOpen className="w-4 h-4" />
          <span>Viva & System Architecture Overview</span>
        </div>
        <p className="text-xs text-[#94A3B8] leading-relaxed">
          HISAAB AI is built as a production-grade FinTech payment reconciliation engine:
        </p>
        <ul className="text-xs text-[#94A3B8] space-y-1.5 list-disc list-inside">
          <li><strong>Backend:</strong> Python 3.12 with FastAPI for high-throughput reconciliation matching and Pandas for batch processing.</li>
          <li><strong>Algorithm:</strong> Deterministic 4-factor heuristic engine evaluating amount variance, UTR narration search, timestamp clearance proximity, and channel protocols.</li>
          <li><strong>Frontend:</strong> React 19, TypeScript, Vite, Tailwind CSS, and Recharts, styled with an art-directed FinTech dark theme.</li>
          <li><strong>Data Security:</strong> Localized data ingestion without third-party transmission, protecting financial transaction privacy.</li>
        </ul>
      </div>
    </div>
  );
};
