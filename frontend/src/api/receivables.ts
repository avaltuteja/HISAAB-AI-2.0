const BASE = import.meta.env.VITE_API_BASE_URL || '';

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${BASE}/api${path}`, init);
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try { const data = await response.json(); message = data.detail || message; } catch { /* empty */ }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: 'POST', headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined });
}

export type Customer = { id:number; external_ref:string; name:string; company_name?:string; email?:string; phone?:string; gstin?:string; credit_days:number; credit_limit?:string; total_invoiced:string; outstanding:string; overdue:string };
export type Invoice = { id:number; invoice_number:string; customer_id:number; customer_name:string; amount:string; issue_date:string; due_date:string; payment_status:string; lifecycle_status:string; dispute_status:string; outstanding:string; overdue_days:number; risk?:{probability_late:number;created_at:string} | null };
export type Dashboard = { organization:{name:string;timezone:string;workspace:string};as_of:string;total_receivables:string;total_outstanding:string;amount_collected:string;overdue_amount:string;due_within_7_days:string;high_risk_exposure:string;collection_rate:number;active_customers:number;pending_followups:number;upcoming_reminders:number;aging:Record<string,string>;risk_distribution:Record<string,number>;monthly_collections:{month:string;amount:string}[];upcoming_due_dates:{invoice_id:number;invoice_number:string;customer_name:string;due_date:string;outstanding:string}[];top_outstanding_customers:{customer_id:number;name:string;outstanding:string}[];collection_priorities:CollectionItem[] };
export type CollectionItem = {invoice_id:number;invoice_number:string;customer_id:number;customer_name:string;due_date:string;days_from_due:number;outstanding:string;risk_probability:number|null;risk_category:string;view:string;priority_score:number;reason:string;promise?:{status:string;promised_date:string}|null};
export type FeatureImportance = {feature:string;mean_auc_decrease:number;std_auc_decrease:number};
export type ModelMetadata = {
  version:string;selected_model:string;dataset_kind:string;dataset_path:string;dataset_sha256?:string;
  row_count:number;feature_count:number;features:string[];train_rows:number;validation_rows:number;test_rows:number;
  validation_permutation_importance:FeatureImportance[];limitations:string[];
  training_issue_end?:string;validation_issue_range?:string[];test_issue_range?:string[];
};
export type ModelMetrics = {
  accuracy:number;precision:number;recall:number;f1:number;roc_auc:number;pr_auc:number;brier_score:number;
  confusion_matrix:number[][];roc_curve?:{false_positive_rate:number[];true_positive_rate:number[]};
  precision_recall_curve?:{recall:number[];precision:number[]};
  calibration_curve?:{mean_predicted:number[];fraction_positive:number[]};
  cold_start_simulated_masked_history?:{roc_auc:number;brier_score:number};naturally_cold_start_test_rows?:number;
};
export type ModelComparison = Record<string,{kind:string;validation?:Partial<ModelMetrics>}>;

export function asArray<T>(value: unknown): T[] {
  return Array.isArray(value) ? value as T[] : [];
}
