export type Role = "admin" | "finance_manager" | "analyst";

export interface User {
  id: number;
  org_id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface BankAccount {
  id: number;
  name: string;
  bank_name: string;
  account_last4: string;
  currency: string;
}

export type StatementSource = "bank" | "internal" | "gateway";

export interface StatementUpload {
  id: number;
  source: StatementSource;
  filename: string;
  status: "pending" | "processed" | "failed";
  bank_account_id: number | null;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  errors: { row: number | null; error: string }[];
  created_at: string;
}

export interface Transaction {
  id: number;
  reference: string | null;
  txn_date: string;
  amount: string;
  currency: string;
  description: string | null;
  counterparty: string | null;
  upload_id: number;
}

export type RunStatus = "queued" | "running" | "completed" | "failed";

export interface ReconciliationRun {
  id: number;
  status: RunStatus;
  bank_account_id: number | null;
  date_from: string | null;
  date_to: string | null;
  params: Record<string, unknown>;
  total_bank: number;
  total_internal: number;
  matched_count: number;
  unmatched_bank: number;
  unmatched_internal: number;
  discrepancy_count: number;
  completion_pct: number;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  created_at: string;
}

export interface Match {
  id: number;
  run_id: number;
  match_type: "exact" | "reference" | "composite" | "amount_date" | "fuzzy";
  confidence: number;
  amount_difference: string;
  date_difference_days: number;
  status: "auto" | "confirmed" | "rejected";
  bank_transaction: Transaction;
  internal_transaction: Transaction;
}

export type DiscrepancyType =
  | "missing_in_bank"
  | "missing_in_internal"
  | "duplicate"
  | "amount_mismatch"
  | "date_mismatch"
  | "anomaly";

export type DiscrepancyStatus = "open" | "investigating" | "resolved" | "ignored";

export interface Discrepancy {
  id: number;
  run_id: number;
  type: DiscrepancyType;
  severity: "low" | "medium" | "high";
  status: DiscrepancyStatus;
  bank_txn_id: number | null;
  internal_txn_id: number | null;
  amount: string | null;
  description: string;
  details: Record<string, unknown>;
  resolution_note: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface Overview {
  total_bank_transactions: number;
  total_internal_transactions: number;
  latest_run_id: number | null;
  matched: number;
  unmatched: number;
  discrepancies_open: number;
  completion_pct: number;
  unreconciled_amount: string;
  discrepancies_by_type: Record<string, number>;
  match_types: Record<string, number>;
}

export interface TrendPoint {
  period: string;
  bank_count: number;
  internal_count: number;
  bank_amount: string;
  internal_amount: string;
}

export interface AuditLog {
  id: number;
  user_id: number | null;
  action: string;
  entity_type: string;
  entity_id: number | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface Notification {
  id: number;
  level: "info" | "success" | "warning" | "error";
  title: string;
  message: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationList {
  items: Notification[];
  unread: number;
}
