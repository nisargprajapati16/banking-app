export type UserRole = "customer" | "admin";

export type AccountType = "checking" | "savings";

export type AccountStatus = "active" | "frozen";

export type TransactionType =
  "deposit" | "withdrawal" | "transfer_out" | "transfer_in";

export type TransactionFilterType = TransactionType | "transfer";

export type AuditOutcome = "success" | "failure";

export type AuditAction =
  | "user_registered"
  | "login_succeeded"
  | "login_failed"
  | "logout"
  | "account_created"
  | "deposit_succeeded"
  | "deposit_failed"
  | "withdrawal_succeeded"
  | "withdrawal_failed"
  | "transfer_succeeded"
  | "transfer_failed"
  | "account_frozen"
  | "account_unfrozen"
  | "access_denied";

export interface ApiErrorDetail {
  field?: string | null;
  reason: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details: ApiErrorDetail[];
}

export interface ApiErrorResponse {
  error: ApiErrorBody;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  date_of_birth: string | null;
  role: UserRole;
  created_at: string;
}

export interface RegisterRequest {
  full_name: string;
  email: string;
  date_of_birth: string;
  password: string;
}

export interface RegisterResponse {
  user: User;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface LogoutResponse {
  message: string;
}

export interface Account {
  id: string;
  user_id: string;
  account_number: string;
  account_type: AccountType;
  nickname: string | null;
  status: AccountStatus;
  balance: string;
  currency: string;
  created_at: string;
  updated_at: string;
}

export interface AccountListResponse {
  items: Account[];
}

export interface CreateAccountRequest {
  account_type: AccountType;
  nickname?: string | null;
}

export interface Transaction {
  id: string;
  account_id: string;
  transaction_type: TransactionType;
  amount: string;
  balance_after: string;
  currency: string;
  transfer_id: string | null;
  counterparty_account_id: string | null;
  counterparty_account_number?: string | null;
  description: string | null;
  created_at: string;
}

export interface DepositWithdrawRequest {
  amount: string;
  description?: string;
}

export interface DepositWithdrawAccountSummary {
  id: string;
  account_number: string;
  status: AccountStatus;
  balance: string;
  currency: string;
}

export interface DepositWithdrawResponse {
  transaction: Transaction;
  account: DepositWithdrawAccountSummary;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_count: number;
  total_pages: number;
}

export interface TransactionListResponse {
  items: Transaction[];
  pagination: PaginationMeta;
}

export interface TransactionQueryParams {
  page?: number;
  page_size?: number;
  type?: TransactionFilterType | "";
  start_date?: string;
  end_date?: string;
}

export interface TransferRequest {
  source_account_id: string;
  destination_account_id?: string;
  destination_account_number?: string;
  amount: string;
  description?: string;
}

export interface TransferDetail {
  id: string;
  source_account_id: string;
  source_account_number: string;
  destination_account_id: string;
  destination_account_number: string;
  amount: string;
  currency: string;
  description: string | null;
  source_balance_after: string;
  created_at: string;
}

export interface TransferResponse {
  transfer: TransferDetail;
  idempotency_key: string;
  idempotent_replay: boolean;
}

export interface AdminAccountOwner {
  id: string;
  full_name: string;
  email: string;
}

export interface AdminAccount {
  id: string;
  account_number: string;
  account_type: AccountType;
  nickname: string | null;
  status: AccountStatus;
  balance: string;
  currency: string;
  owner: AdminAccountOwner;
  created_at: string;
  updated_at: string;
}

export interface AdminAccountListResponse {
  items: AdminAccount[];
  pagination: PaginationMeta;
}

export interface AdminAccountQueryParams {
  page?: number;
  page_size?: number;
  status?: AccountStatus | "";
  account_type?: AccountType | "";
  search?: string;
}

export interface FreezeReasonRequest {
  reason: string;
}

export interface AuditLogItem {
  id: string;
  actor_user_id: string | null;
  actor_role: string | null;
  action: AuditAction;
  outcome: AuditOutcome;
  target_type: string | null;
  target_id: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  pagination: PaginationMeta;
}

export interface AuditLogQueryParams {
  page?: number;
  page_size?: number;
  action?: AuditAction | "";
  outcome?: AuditOutcome | "";
  actor_id?: string;
  target_id?: string;
  start_date?: string;
  end_date?: string;
}
