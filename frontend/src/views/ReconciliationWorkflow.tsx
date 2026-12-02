import React, { useState, useRef } from 'react';
import {
  UploadCloud,
  FileSpreadsheet,
  CheckCircle2,
  Play,
  Download,
  ArrowRight,
  Check
} from 'lucide-react';

import { api } from '../api/client';
import { ReconcileRunResponse } from '../types';
import { useApp } from '../context/AppContext';
import { useToast } from '../context/ToastContext';

export const ReconciliationWorkflow: React.FC = () => {
  const { setActiveTab, triggerDataRefresh } = useApp();
  const { addToast } = useToast();

  const [gatewayFile, setGatewayFile] = useState<File | null>(null);
  const [bankFile, setBankFile] = useState<File | null>(null);

  const [gatewayPreview, setGatewayPreview] = useState<string[][]>([]);
  const [bankPreview, setBankPreview] = useState<string[][]>([]);

  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [processingStep, setProcessingStep] = useState<number>(0);
  const [result, setResult] = useState<ReconcileRunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const gtwInputRef = useRef<HTMLInputElement>(null);
  const bankInputRef = useRef<HTMLInputElement>(null);

  // Parse CSV preview (first 4 rows)
  const parseCsvPreview = (file: File, setter: (val: string[][]) => void) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      const text = e.target?.result as string;
      if (!text) return;
      const lines = text.split('\n').filter(l => l.trim().length > 0).slice(0, 5);
      const rows = lines.map(line => line.split(',').map(c => c.trim().replace(/^"|"$/g, '')));
      setter(rows);
    };
    reader.readAsText(file);
  };

  const handleGatewayFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      if (!file.name.endsWith('.csv')) {
        addToast('error', 'Invalid File Type', 'Please upload a CSV file (.csv) for the payment gateway.');
        return;
      }
      setGatewayFile(file);
      parseCsvPreview(file, setGatewayPreview);
    }
  };

  const handleBankFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      if (!file.name.endsWith('.csv')) {
        addToast('error', 'Invalid File Type', 'Please upload a CSV file (.csv) for the bank statement.');
        return;
      }
      setBankFile(file);
      parseCsvPreview(file, setBankPreview);
    }
  };

  // Run reconciliation pipeline
  const handleRunReconciliation = async () => {
    setIsProcessing(true);
    setError(null);
    setResult(null);

    // Step 1
    setProcessingStep(1);

    try {
      await new Promise(r => setTimeout(r, 400));
      setProcessingStep(2);

      await new Promise(r => setTimeout(r, 400));
      setProcessingStep(3);

      const res = await api.runReconciliation(gatewayFile || undefined, bankFile || undefined);
      
      setProcessingStep(4);
      await new Promise(r => setTimeout(r, 300));

      setResult(res);
      addToast('success', 'Reconciliation Complete', `Successfully processed ${res.total_processed} transactions.`);
      triggerDataRefresh();
    } catch (err: any) {
      setError(err.message || 'Failed to complete reconciliation.');
      addToast('error', 'Reconciliation Failed', err.message || 'Unknown error occurred.');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleReset = () => {
    setGatewayFile(null);
    setBankFile(null);
    setGatewayPreview([]);
    setBankPreview([]);
    setResult(null);
    setError(null);
    setProcessingStep(0);
  };

  // Download sample CSVs
  const handleDownloadSample = (type: 'gateway' | 'bank') => {
    let content = '';
    let filename = '';

    if (type === 'gateway') {
      filename = 'sample_gateway_transactions.csv';
      content = `transaction_id,order_id,amount,currency,fee,tax,status,method,customer_identifier,utr,timestamp
pay_SAMPLE_01,ord_1001,4999.00,INR,99.98,18.00,captured,UPI,priya@okhdfcbank,429810293841,2026-10-24T09:05:00
pay_SAMPLE_02,ord_1002,7500.00,INR,150.00,27.00,captured,CreditCard,karan@hdfc,429810378901,2026-10-24T10:00:00
pay_SAMPLE_03,ord_1003,18900.00,INR,378.00,68.04,captured,NetBanking,dev@pnb,429810489912,2026-10-24T11:20:00`;
    } else {
      filename = 'sample_bank_statements.csv';
      content = `bank_tx_id,booking_date,value_date,narration,reference_utr,credit_amount,debit_amount,status,timestamp
BNK-SAMPLE-01,2026-10-24,2026-10-24,UPI/CR/429810293841/HISAABPAY/priya,429810293841,4999.00,0.0,CLEARED,2026-10-24T09:05:38
BNK-SAMPLE-02,2026-10-24,2026-10-24,CC-SETTLE/CR/429810378901/HISAAB-NET,429810378901,7323.00,0.0,CLEARED,2026-10-24T10:05:00
BNK-SAMPLE-03,2026-10-24,2026-10-24,NEFT/CR/429810599120/APEX_SOLUTIONS,429810599120,45000.00,0.0,CLEARED,2026-10-24T12:15:00`;
    }

    const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    addToast('info', 'Sample Downloaded', `Downloaded ${filename} for testing.`);
  };

  return (
    <div className="p-4 sm:p-8 space-y-8 max-w-[1600px] mx-auto">
      {error&&<div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">{error}</div>}
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#F3F5FA] tracking-tight">
            Automated Reconciliation Pipeline
          </h1>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Ingest payment gateway settlement files and bank statements to run deterministic multi-factor matching.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => handleDownloadSample('gateway')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-medium text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <Download className="w-3.5 h-3.5 text-[#6485FF]" />
            Sample Gateway CSV
          </button>
          <button
            onClick={() => handleDownloadSample('bank')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-medium text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
          >
            <Download className="w-3.5 h-3.5 text-[#35D6B0]" />
            Sample Bank CSV
          </button>
        </div>
      </div>

      {/* Upload Dropzones */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Gateway Upload Box */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-[#6485FF]" />
              <h2 className="text-sm font-semibold text-[#F3F5FA]">1. Payment Gateway Transactions</h2>
            </div>
            <span className="text-[10px] text-[#94A3B8] font-mono">Razorpay / Cashfree CSV</span>
          </div>

          <div
            onClick={() => gtwInputRef.current?.click()}
            className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all ${
              gatewayFile
                ? 'border-[#6485FF] bg-[#6485FF]/5'
                : 'border-[#28354A] hover:border-[#6485FF]/60 hover:bg-[#161F33]/40'
            }`}
          >
            <input
              ref={gtwInputRef}
              type="file"
              accept=".csv"
              onChange={handleGatewayFileChange}
              className="hidden"
            />
            <div className="w-10 h-10 rounded-xl bg-[#161F33] border border-[#2B3852] flex items-center justify-center text-[#6485FF] mx-auto mb-3">
              <UploadCloud className="w-5 h-5" />
            </div>

            {gatewayFile ? (
              <div className="space-y-1">
                <p className="text-xs font-semibold text-[#F3F5FA] font-mono">{gatewayFile.name}</p>
                <p className="text-[11px] text-[#34D399] flex items-center justify-center gap-1">
                  <Check className="w-3.5 h-3.5" /> {(gatewayFile.size / 1024).toFixed(1)} KB loaded
                </p>
              </div>
            ) : (
              <div className="space-y-1">
                <p className="text-xs font-medium text-[#F3F5FA]">Drop Gateway CSV or Click to Browse</p>
                <p className="text-[10px] text-[#64748B]">Columns: transaction_id, order_id, amount, status, utr</p>
              </div>
            )}
          </div>

          {/* Preview snippet if file loaded */}
          {gatewayPreview.length > 0 && (
            <div className="space-y-1.5 pt-2">
              <span className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider block">File Preview</span>
              <div className="overflow-x-auto rounded-lg border border-[#1F2735] bg-[#0D111B] p-2 text-[10px] font-mono">
                <table className="w-full text-left">
                  <tbody>
                    {gatewayPreview.map((row, i) => (
                      <tr key={i} className={i === 0 ? 'text-[#6485FF] font-semibold border-b border-[#252D3B]' : 'text-[#94A3B8]'}>
                        {row.slice(0, 4).map((cell, j) => (
                          <td key={j} className="py-1 px-1.5 truncate max-w-[100px]">{cell}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Bank Statement Upload Box */}
        <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-lg space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-[#35D6B0]" />
              <h2 className="text-sm font-semibold text-[#F3F5FA]">2. Bank Statement Ledger</h2>
            </div>
            <span className="text-[10px] text-[#94A3B8] font-mono">HDFC / ICICI / SBI CSV</span>
          </div>

          <div
            onClick={() => bankInputRef.current?.click()}
            className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all ${
              bankFile
                ? 'border-[#35D6B0] bg-[#35D6B0]/5'
                : 'border-[#28354A] hover:border-[#35D6B0]/60 hover:bg-[#161F33]/40'
            }`}
          >
            <input
              ref={bankInputRef}
              type="file"
              accept=".csv"
              onChange={handleBankFileChange}
              className="hidden"
            />
            <div className="w-10 h-10 rounded-xl bg-[#161F33] border border-[#2B3852] flex items-center justify-center text-[#35D6B0] mx-auto mb-3">
              <FileSpreadsheet className="w-5 h-5" />
            </div>

            {bankFile ? (
              <div className="space-y-1">
                <p className="text-xs font-semibold text-[#F3F5FA] font-mono">{bankFile.name}</p>
                <p className="text-[11px] text-[#34D399] flex items-center justify-center gap-1">
                  <Check className="w-3.5 h-3.5" /> {(bankFile.size / 1024).toFixed(1)} KB loaded
                </p>
              </div>
            ) : (
              <div className="space-y-1">
                <p className="text-xs font-medium text-[#F3F5FA]">Drop Bank Statement CSV or Click to Browse</p>
                <p className="text-[10px] text-[#64748B]">Columns: bank_tx_id, narration, credit_amount, reference_utr</p>
              </div>
            )}
          </div>

          {/* Preview snippet if file loaded */}
          {bankPreview.length > 0 && (
            <div className="space-y-1.5 pt-2">
              <span className="text-[10px] uppercase font-semibold text-[#64748B] tracking-wider block">File Preview</span>
              <div className="overflow-x-auto rounded-lg border border-[#1F2735] bg-[#0D111B] p-2 text-[10px] font-mono">
                <table className="w-full text-left">
                  <tbody>
                    {bankPreview.map((row, i) => (
                      <tr key={i} className={i === 0 ? 'text-[#35D6B0] font-semibold border-b border-[#252D3B]' : 'text-[#94A3B8]'}>
                        {row.slice(0, 4).map((cell, j) => (
                          <td key={j} className="py-1 px-1.5 truncate max-w-[100px]">{cell}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Execution Actions & Live Progress */}
      <div className="p-6 rounded-2xl bg-[#111827] border border-[#252D3B] shadow-xl space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-[#F3F5FA]">Reconciliation Matching Engine</h3>
            <p className="text-xs text-[#94A3B8]">
              {gatewayFile && bankFile
                ? 'Ready to process uploaded files through the multi-factor rule engine.'
                : 'Upload custom CSVs above or run reconciliation against the baseline verified dataset.'}
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={handleReset}
              className="px-4 py-2 rounded-xl bg-[#161F33] hover:bg-[#1E2B47] text-xs font-medium text-[#94A3B8] border border-[#252D3B] transition-colors"
            >
              Reset Files
            </button>
            <button
              disabled={isProcessing}
              onClick={handleRunReconciliation}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-[#6485FF] to-[#4F6EDB] text-white text-xs font-semibold hover:brightness-110 active:scale-95 transition-all shadow-lg shadow-[#6485FF]/25 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Play className="w-3.5 h-3.5 fill-white" />
              {isProcessing ? 'Processing Engine...' : 'Execute Matching Engine'}
            </button>
          </div>
        </div>

        {/* Live Processing Pipeline Stepper */}
        {isProcessing && (
          <div className="p-4 rounded-xl bg-[#0D111B] border border-[#252D3B] space-y-3 animate-in fade-in">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#6485FF] flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-[#6485FF] animate-ping" />
                Pipeline Execution in Progress
              </span>
              <span className="font-mono text-[#94A3B8]">Step {processingStep} of 4</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 text-xs">
              <div className={`p-2 rounded-lg border ${processingStep >= 1 ? 'border-[#6485FF]/50 bg-[#6485FF]/10 text-[#6485FF]' : 'border-[#1F2735] text-[#64748B]'}`}>
                1. Parsing CSV Records
              </div>
              <div className={`p-2 rounded-lg border ${processingStep >= 2 ? 'border-[#6485FF]/50 bg-[#6485FF]/10 text-[#6485FF]' : 'border-[#1F2735] text-[#64748B]'}`}>
                2. UTR & Order Normalization
              </div>
              <div className={`p-2 rounded-lg border ${processingStep >= 3 ? 'border-[#6485FF]/50 bg-[#6485FF]/10 text-[#6485FF]' : 'border-[#1F2735] text-[#64748B]'}`}>
                3. Multi-Factor Heuristic Matching
              </div>
              <div className={`p-2 rounded-lg border ${processingStep >= 4 ? 'border-[#10B981]/50 bg-[#10B981]/10 text-[#10B981]' : 'border-[#1F2735] text-[#64748B]'}`}>
                4. Persisting Audit Ledger
              </div>
            </div>
          </div>
        )}

        {/* Execution Results */}
        {result && (
          <div className="p-5 rounded-xl bg-[#0D111B] border border-[#10B981]/30 shadow-2xl space-y-4 animate-in fade-in slide-in-from-bottom-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-5 h-5 text-[#10B981]" />
                <h4 className="text-sm font-semibold text-[#F3F5FA]">{result.message}</h4>
              </div>
              <span className="text-xs font-mono px-2.5 py-0.5 rounded-full bg-[#10B981]/15 text-[#34D399] border border-[#10B981]/30">
                Match Rate: {result.summary.match_rate}%
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-3 rounded-lg bg-[#111827] border border-[#1F2735]">
                <span className="text-[10px] text-[#64748B] uppercase block">Total Processed</span>
                <span className="text-lg font-bold text-[#F3F5FA]">{result.total_processed}</span>
              </div>
              <div className="p-3 rounded-lg bg-[#111827] border border-[#10B981]/25">
                <span className="text-[10px] text-[#34D399] uppercase block">Matched</span>
                <span className="text-lg font-bold text-[#34D399]">{result.matched_count}</span>
              </div>
              <div className="p-3 rounded-lg bg-[#111827] border border-[#F59E0B]/25">
                <span className="text-[10px] text-[#FBBF24] uppercase block">Needs Review</span>
                <span className="text-lg font-bold text-[#FBBF24]">{result.review_count}</span>
              </div>
              <div className="p-3 rounded-lg bg-[#111827] border border-[#EF4444]/25">
                <span className="text-[10px] text-[#F87171] uppercase block">Unmatched</span>
                <span className="text-lg font-bold text-[#F87171]">{result.unmatched_count}</span>
              </div>
            </div>

            <div className="pt-2 flex justify-end gap-3">
              <button
                onClick={() => setActiveTab('overview')}
                className="px-4 py-2 rounded-xl bg-[#161F33] hover:bg-[#1C2740] text-xs font-semibold text-[#94A3B8] hover:text-[#F3F5FA] border border-[#252D3B] transition-colors"
              >
                View Dashboard
              </button>
              <button
                onClick={() => setActiveTab('investigations')}
                className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#6485FF] hover:bg-[#5274EE] text-xs font-semibold text-white transition-all shadow-md shadow-[#6485FF]/20"
              >
                Inspect Discrepancies <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
