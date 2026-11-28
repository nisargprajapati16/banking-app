import { apiFetch } from "./client";
import type {
  AdminAccount,
  AdminAccountListResponse,
  AdminAccountQueryParams,
  AuditLogListResponse,
  AuditLogQueryParams,
  FreezeReasonRequest,
} from "../types/api";

export function listAdminAccounts(
  params: AdminAccountQueryParams = {},
): Promise<AdminAccountListResponse> {
  const search = new URLSearchParams();
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.page_size !== undefined)
    search.set("page_size", String(params.page_size));
  if (params.status) search.set("status", params.status);
  if (params.account_type) search.set("account_type", params.account_type);
  if (params.search && params.search.trim())
    search.set("search", params.search.trim());

  const qs = search.toString();
  return apiFetch<AdminAccountListResponse>(
    `/admin/accounts${qs ? `?${qs}` : ""}`,
  );
}

export function freezeAccount(
  accountId: string,
  payload: FreezeReasonRequest,
): Promise<AdminAccount> {
  return apiFetch<AdminAccount>(
    `/admin/accounts/${encodeURIComponent(accountId)}/freeze`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function unfreezeAccount(
  accountId: string,
  payload: FreezeReasonRequest,
): Promise<AdminAccount> {
  return apiFetch<AdminAccount>(
    `/admin/accounts/${encodeURIComponent(accountId)}/unfreeze`,
    {
      method: "POST",
      body: payload,
    },
  );
}

export function listAuditLogs(
  params: AuditLogQueryParams = {},
): Promise<AuditLogListResponse> {
  const search = new URLSearchParams();
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.page_size !== undefined)
    search.set("page_size", String(params.page_size));
  if (params.action) search.set("action", params.action);
  if (params.outcome) search.set("outcome", params.outcome);
  if (params.actor_id && params.actor_id.trim()) {
    search.set("actor_id", params.actor_id.trim());
  }
  if (params.target_id && params.target_id.trim()) {
    search.set("target_id", params.target_id.trim());
  }
  if (params.start_date) search.set("start_date", params.start_date);
  if (params.end_date) search.set("end_date", params.end_date);

  const qs = search.toString();
  return apiFetch<AuditLogListResponse>(
    `/admin/audit-logs${qs ? `?${qs}` : ""}`,
  );
}
