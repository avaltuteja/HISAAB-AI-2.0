import {
  SummaryResponse,
  TransactionListResponse,
  Transaction,
  AnalyticsResponse,
  ReconcileRunResponse,
  FilterParams
} from '../types';

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export class ApiError extends Error {
  status: number;
  data: any;

  constructor(message: string, status: number, data?: any) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let errorDetail = `HTTP ${response.status}: ${response.statusText}`;
    let errorData = null;
    try {
      errorData = await response.json();
      if (errorData && errorData.detail) {
        errorDetail = errorData.detail;
      }
    } catch {
      // response wasn't JSON
    }
    throw new ApiError(errorDetail, response.status, errorData);
  }
  return response.json();
}

export const api = {
  async getHealth(): Promise<{ status: string; service: string; engine_version: string; active_records: number }> {
    const res = await fetch(`${BASE_URL}/api/health`);
    return handleResponse(res);
  },

  async getSummary(): Promise<SummaryResponse> {
    const res = await fetch(`${BASE_URL}/api/summary`);
    return handleResponse<SummaryResponse>(res);
  },

  async getTransactions(params: FilterParams = {}): Promise<TransactionListResponse> {
    const query = new URLSearchParams();
    if (params.search) query.set('search', params.search);
    if (params.status && params.status !== 'ALL') query.set('status', params.status);
    if (params.resolution_type && params.resolution_type !== 'ALL') query.set('resolution_type', params.resolution_type);
    if (params.gateway_status && params.gateway_status !== 'ALL') query.set('gateway_status', params.gateway_status);
    if (params.bank_status && params.bank_status !== 'ALL') query.set('bank_status', params.bank_status);
    if (params.min_amount !== undefined && params.min_amount !== null && !isNaN(params.min_amount)) {
      query.set('min_amount', String(params.min_amount));
    }
    if (params.max_amount !== undefined && params.max_amount !== null && !isNaN(params.max_amount)) {
      query.set('max_amount', String(params.max_amount));
    }
    if (params.sort_by) query.set('sort_by', params.sort_by);
    if (params.sort_order) query.set('sort_order', params.sort_order);
    if (params.page) query.set('page', String(params.page));
    if (params.page_size) query.set('page_size', String(params.page_size));

    const qs = query.toString();
    const url = `${BASE_URL}/api/transactions${qs ? `?${qs}` : ''}`;
    const res = await fetch(url);
    return handleResponse<TransactionListResponse>(res);
  },

  async getTransactionById(id: string): Promise<Transaction> {
    const res = await fetch(`${BASE_URL}/api/transactions/${encodeURIComponent(id)}`);
    return handleResponse<Transaction>(res);
  },

  async resolveTransaction(id: string, decision: string, notes: string, reviewer = 'Auditor'): Promise<Transaction> {
    const res = await fetch(`${BASE_URL}/api/transactions/${encodeURIComponent(id)}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, notes, reviewer })
    });
    return handleResponse<Transaction>(res);
  },

  async getAnalytics(): Promise<AnalyticsResponse> {
    const res = await fetch(`${BASE_URL}/api/analytics`);
    return handleResponse<AnalyticsResponse>(res);
  },

  async runReconciliation(gatewayFile?: File, bankFile?: File): Promise<ReconcileRunResponse> {
    if (gatewayFile && bankFile) {
      const formData = new FormData();
      formData.append('gateway_file', gatewayFile);
      formData.append('bank_file', bankFile);

      const res = await fetch(`${BASE_URL}/api/reconcile`, {
        method: 'POST',
        body: formData
      });
      return handleResponse<ReconcileRunResponse>(res);
    } else {
      const res = await fetch(`${BASE_URL}/api/reconcile`, {
        method: 'POST'
      });
      return handleResponse<ReconcileRunResponse>(res);
    }
  },

  async resetSeedData(): Promise<{ message: string }> {
    const res = await fetch(`${BASE_URL}/api/reconciliation/reset`, {
      method: 'POST'
    });
    return handleResponse<{ message: string }>(res);
  }
};
