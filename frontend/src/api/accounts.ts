import { apiFetch } from "./client";
import type {
  Account,
  AccountListResponse,
  CreateAccountRequest,
  DepositWithdrawRequest,
  DepositWithdrawResponse,
  TransactionListResponse,
  TransactionQueryParams,
} from "../types/api";

export function listAccounts(): Promise<AccountListResponse> {
  return apiFetch<AccountListResponse>("/accounts");
}

export function createAccount(payload: CreateAccountRequest): Promise<Account> {
  return apiFetch<Account>("/accounts", {
    method: "POST",
    body: payload,
  });
}

export function getAccount(accountId: string): Promise<Account> {
  return apiFetch<Account>(`/accounts/${encodeURIComponent(accountId)}`);
}

export function depositToAccount(
  accountId: string,
  payload: DepositWithdrawRequest,
): Promise<DepositWithdrawResponse> {
  return apiFetch<DepositWithdrawResponse>(
    `/accounts/${encodeURIComponent(accountId)}/deposit`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function withdrawFromAccount(
  accountId: string,
  payload: DepositWithdrawRequest,
): Promise<DepositWithdrawResponse> {
  return apiFetch<DepositWithdrawResponse>(
    `/accounts/${encodeURIComponent(accountId)}/withdraw`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function listAccountTransactions(
  accountId: string,
  params: TransactionQueryParams = {},
): Promise<TransactionListResponse> {
  const search = new URLSearchParams();
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.page_size !== undefined)
    search.set("page_size", String(params.page_size));
  if (params.type) search.set("type", params.type);
  if (params.start_date) search.set("start_date", params.start_date);
  if (params.end_date) search.set("end_date", params.end_date);

  const qs = search.toString();
  const suffix = qs ? `?${qs}` : "";
  return apiFetch<TransactionListResponse>(
    `/accounts/${encodeURIComponent(accountId)}/transactions${suffix}`,
  );
}
