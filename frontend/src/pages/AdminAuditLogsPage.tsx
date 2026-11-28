import { useCallback, useEffect, useState, type FormEvent } from "react";
import { listAuditLogs } from "../api/admin";
import { ApiClientError } from "../api/client";
import { ErrorBanner } from "../components/ErrorBanner";
import { Layout } from "../components/Layout";
import { Pagination } from "../components/Pagination";
import type {
  AuditAction,
  AuditLogItem,
  AuditOutcome,
  PaginationMeta,
} from "../types/api";
import { formatDateTime } from "../utils/format";

const AUDIT_ACTIONS: AuditAction[] = [
  "user_registered",
  "login_succeeded",
  "login_failed",
  "logout",
  "account_created",
  "deposit_succeeded",
  "deposit_failed",
  "withdrawal_succeeded",
  "withdrawal_failed",
  "transfer_succeeded",
  "transfer_failed",
  "account_frozen",
  "account_unfrozen",
  "access_denied",
];

export function AdminAuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [pagination, setPagination] = useState<PaginationMeta>({
    page: 1,
    page_size: 20,
    total_count: 0,
    total_pages: 0,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiClientError | string | null>(null);

  const [actionInput, setActionInput] = useState<AuditAction | "">("");
  const [outcomeInput, setOutcomeInput] = useState<AuditOutcome | "">("");
  const [actorIdInput, setActorIdInput] = useState("");
  const [targetIdInput, setTargetIdInput] = useState("");
  const [startDateInput, setStartDateInput] = useState("");
  const [endDateInput, setEndDateInput] = useState("");

  const [appliedFilters, setAppliedFilters] = useState<{
    action: AuditAction | "";
    outcome: AuditOutcome | "";
    actor_id: string;
    target_id: string;
    start_date: string;
    end_date: string;
    page: number;
  }>({
    action: "",
    outcome: "",
    actor_id: "",
    target_id: "",
    start_date: "",
    end_date: "",
    page: 1,
  });

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listAuditLogs({
        page: appliedFilters.page,
        page_size: 20,
        action: appliedFilters.action,
        outcome: appliedFilters.outcome,
        actor_id: appliedFilters.actor_id,
        target_id: appliedFilters.target_id,
        start_date: appliedFilters.start_date || undefined,
        end_date: appliedFilters.end_date || undefined,
      });
      setLogs(res.items);
      setPagination(res.pagination);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError("Unable to load audit logs.");
      }
    } finally {
      setLoading(false);
    }
  }, [appliedFilters]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const handleApply = (e: FormEvent) => {
    e.preventDefault();
    setAppliedFilters({
      action: actionInput,
      outcome: outcomeInput,
      actor_id: actorIdInput.trim(),
      target_id: targetIdInput.trim(),
      start_date: startDateInput,
      end_date: endDateInput,
      page: 1,
    });
  };

  const handleReset = () => {
    setActionInput("");
    setOutcomeInput("");
    setActorIdInput("");
    setTargetIdInput("");
    setStartDateInput("");
    setEndDateInput("");
    setAppliedFilters({
      action: "",
      outcome: "",
      actor_id: "",
      target_id: "",
      start_date: "",
      end_date: "",
      page: 1,
    });
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Security &amp; Compliance Audit Logs
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Immutable chronological record of authentication, ledger operations,
            access denials, and administrative actions.
          </p>
        </div>

        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
          <form
            onSubmit={handleApply}
            className="grid gap-3 border-b border-slate-200 p-5 sm:grid-cols-2 lg:grid-cols-4"
          >
            <div>
              <label
                htmlFor="audit-action"
                className="block text-xs font-medium text-slate-600"
              >
                Action
              </label>
              <select
                id="audit-action"
                value={actionInput}
                onChange={(e) =>
                  setActionInput(e.target.value as AuditAction | "")
                }
                className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              >
                <option value="">All Actions</option>
                {AUDIT_ACTIONS.map((act) => (
                  <option key={act} value={act}>
                    {act}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="audit-outcome"
                className="block text-xs font-medium text-slate-600"
              >
                Outcome
              </label>
              <select
                id="audit-outcome"
                value={outcomeInput}
                onChange={(e) =>
                  setOutcomeInput(e.target.value as AuditOutcome | "")
                }
                className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              >
                <option value="">All Outcomes</option>
                <option value="success">Success</option>
                <option value="failure">Failure</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="audit-actor"
                className="block text-xs font-medium text-slate-600"
              >
                Actor User ID
              </label>
              <input
                id="audit-actor"
                type="text"
                value={actorIdInput}
                onChange={(e) => setActorIdInput(e.target.value)}
                placeholder="UUID"
                className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 font-mono text-xs text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label
                htmlFor="audit-target"
                className="block text-xs font-medium text-slate-600"
              >
                Target ID
              </label>
              <input
                id="audit-target"
                type="text"
                value={targetIdInput}
                onChange={(e) => setTargetIdInput(e.target.value)}
                placeholder="UUID"
                className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 font-mono text-xs text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label
                htmlFor="audit-start"
                className="block text-xs font-medium text-slate-600"
              >
                Start Date
              </label>
              <input
                id="audit-start"
                type="date"
                value={startDateInput}
                onChange={(e) => setStartDateInput(e.target.value)}
                className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div>
              <label
                htmlFor="audit-end"
                className="block text-xs font-medium text-slate-600"
              >
                End Date
              </label>
              <input
                id="audit-end"
                type="date"
                value={endDateInput}
                onChange={(e) => setEndDateInput(e.target.value)}
                className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
              />
            </div>

            <div className="flex items-end gap-2 sm:col-span-2">
              <button
                type="submit"
                className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
              >
                Filter Logs
              </button>
              <button
                type="button"
                onClick={handleReset}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Reset
              </button>
            </div>
          </form>

          {loading ? (
            <div className="p-8 text-center text-sm text-slate-500">
              Loading audit logs...
            </div>
          ) : logs.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500">
              No audit log entries match the current filters.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Outcome</th>
                    <th className="px-4 py-3">Actor</th>
                    <th className="px-4 py-3">Target</th>
                    <th className="px-4 py-3">Metadata</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {logs.map((item) => (
                    <tr
                      key={item.id}
                      className="align-top hover:bg-slate-50/70"
                    >
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                        {formatDateTime(item.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-900">
                        {item.action}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium capitalize ${
                            item.outcome === "success"
                              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                              : "border-rose-200 bg-rose-50 text-rose-700"
                          }`}
                        >
                          {item.outcome}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        <div className="font-medium capitalize text-slate-800">
                          {item.actor_role || "anonymous"}
                        </div>
                        {item.actor_user_id && (
                          <div className="font-mono text-[11px] text-slate-500">
                            {item.actor_user_id}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {item.target_type ? (
                          <>
                            <div className="font-medium text-slate-800">
                              {item.target_type}
                            </div>
                            {item.target_id && (
                              <div className="font-mono text-[11px] text-slate-500">
                                {item.target_id}
                              </div>
                            )}
                          </>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="max-w-xs px-4 py-3">
                        {item.metadata &&
                        Object.keys(item.metadata).length > 0 ? (
                          <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-700">
                            {JSON.stringify(item.metadata, null, 2)}
                          </pre>
                        ) : (
                          <span className="text-xs text-slate-400">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <Pagination
            pagination={pagination}
            onPageChange={(page) =>
              setAppliedFilters((prev) => ({ ...prev, page }))
            }
          />
        </div>
      </div>
    </Layout>
  );
}
