export type ReconciliationStatus = 'MATCHED' | 'NEEDS_REVIEW' | 'UNMATCHED';

export interface RuleDetail {
  score: number;
  max: number;
  passed: boolean;
  detail: string;
}

export interface AuditTrailEntry {
  step: string;
  timestamp: string;
  actor: string;
  details: string;
}

export interface GatewayRecord {
  transaction_id?: string;
  order_id?: string;
  amount?: number;
  currency?: string;
  fee?: number;
  tax?: number;
  status?: string;
  method?: string;
  customer?: string;
  utr?: string;
  timestamp?: string;
}

export interface BankRecord {
  bank_tx_id?: string;
  reference_utr?: string;
  narration?: string;
  amount?: number;
  status?: string;
  timestamp?: string;
}

export interface Transaction {
  id: string;
  reference?: string | null;
  order_id?: string | null;
  amount: number;
  currency: string;
  gateway_status: string;
  bank_status: string;
  reconciliation_status: ReconciliationStatus;
  confidence_score: number;
  category: string;
  payment_method?: string | null;
  customer?: string | null;
  explanation: string;
  updated_at: string;
  resolution_type?: 'AUTOMATED_MATCH' | 'MANUALLY_RESOLVED' | 'FLAGGED_MANUAL' | 'UNRESOLVED' | string | null;
  original_engine_status?: 'MATCHED' | 'NEEDS_REVIEW' | 'UNMATCHED' | string | null;
  gateway_record?: GatewayRecord | null;
  bank_record?: BankRecord | null;
  rule_breakdown?: Record<string, RuleDetail>;
  audit_trail?: AuditTrailEntry[];
}

export interface ReconciliationHealth {
  matched: number;
  needs_review: number;
  unmatched: number;
  matched_percentage: number;
  needs_review_percentage: number;
  unmatched_percentage: number;
}

export interface ActivityPoint {
  time_bucket: string;
  reconciled: number;
  unresolved: number;
  total_volume: number;
}

export interface SummaryResponse {
  total_transactions: number;
  total_amount: number;
  matched_count: number;
  matched_amount: number;
  review_count: number;
  review_amount: number;
  unmatched_count: number;
  unmatched_amount: number;
  match_rate: number;
  currency: string;
  health: ReconciliationHealth;
  activity: ActivityPoint[];
}

export interface TransactionListResponse {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AnalyticsResponse {
  total_volume: number;
  match_rate: number;
  status_breakdown: Record<string, number>;
  category_breakdown: Record<string, number>;
  payment_method_breakdown: Record<string, number>;
  score_distribution: Array<{ bracket: string; count: number }>;
  discrepancy_amounts: Record<string, number>;
}

export interface ReconcileRunResponse {
  message: string;
  total_processed: number;
  matched_count: number;
  review_count: number;
  unmatched_count: number;
  summary: SummaryResponse;
}

export interface FilterParams {
  search?: string;
  status?: string;
  resolution_type?: string;
  gateway_status?: string;
  bank_status?: string;
  min_amount?: number;
  max_amount?: number;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
}
