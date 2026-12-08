import { useCallback, useEffect, useState, type FormEvent } from "react";
import { listAdminAccounts } from "../api/admin";
import { ApiClientError } from "../api/client";
import { ErrorBanner } from "../components/ErrorBanner";
import { FreezeActionModal } from "../components/FreezeActionModal";
import { Layout } from "../components/Layout";
import { Pagination } from "../components/Pagination";
import { StatusBadge } from "../components/StatusBadge";
import type {
  AccountStatus,
  AccountType,
  AdminAccount,
  PaginationMeta,
} from "../types/api";
import { formatDateTime, formatUsd } from "../utils/format";

export function AdminAccountsPage() {
  const [accounts, setAccounts] = useState<AdminAccount[]>([]);
  const [pagination, setPagination] = useState<PaginationMeta>({
    page: 1,
    page_size: 20,
    total_count: 0,
    total_pages: 0,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiClientError | string | null>(null);

  const [searchInput, setSearchInput] = useState("");
  const [statusInput, setStatusInput] = useState<AccountStatus | "">("");
  const [typeInput, setTypeInput] = useState<AccountType | "">("");

  const [appliedFilters, setAppliedFilters] = useState<{
    search: string;
    status: AccountStatus | "";
    account_type: AccountType | "";
    page: number;
  }>({
    search: "",
    status: "",
    account_type: "",
    page: 1,
  });

  const [modalAccount, setModalAccount] = useState<AdminAccount | null>(null);
  const [modalAction, setModalAction] = useState<"freeze" | "unfreeze" | null>(
    null,
  );

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listAdminAccounts({
        page: appliedFilters.page,
        page_size: 20,
        status: appliedFilters.status,
        account_type: appliedFilters.account_type,
        search: appliedFilters.search,
      });
      setAccounts(res.items);
      setPagination(res.pagination);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError("Unable to load system accounts.");
      }
    } finally {
      setLoading(false);
    }
  }, [appliedFilters]);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const handleApplyFilters = (e: FormEvent) => {
    e.preventDefault();
    setAppliedFilters({
      search: searchInput.trim(),
      status: statusInput,
      account_type: typeInput,
      page: 1,
    });
  };

  const handleResetFilters = () => {
    setSearchInput("");
    setStatusInput("");
    setTypeInput("");
    setAppliedFilters({
      search: "",
      status: "",
      account_type: "",
      page: 1,
    });
  };

  const handleModalSuccess = (updated: AdminAccount) => {
    setAccounts((prev) =>
      prev.map((acc) => (acc.id === updated.id ? updated : acc)),
    );
    setModalAccount(null);
    setModalAction(null);
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            Account Administration
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Inspect customer bank accounts and freeze or unfreeze accounts with
            audited reasons.
          </p>
        </div>

        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <div className="rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <form
            onSubmit={handleApplyFilters}
            className="grid gap-3 border-b border-slate-200 p-5 dark:border-slate-800 sm:grid-cols-2 lg:grid-cols-5"
          >
            <div className="lg:col-span-2">
              <label
                htmlFor="admin-search"
                className="block text-xs font-medium text-slate-600 dark:text-slate-400"
              >
                Search (Account #, Owner Name, Email)
              </label>
              <input
                id="admin-search"
                type="text"
                maxLength={100}
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="ACC-10000001 or alice@example.com"
                className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
              />
            </div>

            <div>
              <label
                htmlFor="admin-status"
                className="block text-xs font-medium text-slate-600 dark:text-slate-400"
              >
                Status
              </label>
              <select
                id="admin-status"
                value={statusInput}
                onChange={(e) =>
                  setStatusInput(e.target.value as AccountStatus | "")
                }
                className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
              >
                <option value="">All Statuses</option>
                <option value="active">Active</option>
                <option value="frozen">Frozen</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="admin-type"
                className="block text-xs font-medium text-slate-600 dark:text-slate-400"
              >
                Account Type
              </label>
              <select
                id="admin-type"
                value={typeInput}
                onChange={(e) =>
                  setTypeInput(e.target.value as AccountType | "")
                }
                className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
              >
                <option value="">All Types</option>
                <option value="checking">Checking</option>
                <option value="savings">Savings</option>
              </select>
            </div>

            <div className="flex items-end gap-2">
              <button
                type="submit"
                className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
              >
                Apply
              </button>
              <button
                type="button"
                onClick={handleResetFilters}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                Reset
              </button>
            </div>
          </form>

          {loading ? (
            <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
              Loading accounts...
            </div>
          ) : accounts.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
              No accounts found matching the current filters.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Account</th>
                    <th className="px-4 py-3">Owner</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Balance</th>
                    <th className="px-4 py-3">Updated</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white dark:divide-slate-800 dark:bg-slate-900">
                  {accounts.map((acc) => (
                    <tr
                      key={acc.id}
                      className="hover:bg-slate-50/70 dark:hover:bg-slate-800/50"
                    >
                      <td className="px-4 py-3">
                        <div className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">
                          {acc.account_number}
                        </div>
                        <div className="mt-0.5 text-xs capitalize text-slate-500 dark:text-slate-400">
                          {acc.account_type}
                          {acc.nickname ? ` • ${acc.nickname}` : ""}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900 dark:text-slate-100">
                          {acc.owner.full_name}
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400">
                          {acc.owner.email}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <StatusBadge status={acc.status} />
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums text-slate-900 dark:text-slate-100">
                        {formatUsd(acc.balance)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                        {formatDateTime(acc.updated_at)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        {acc.status === "active" ? (
                          <button
                            type="button"
                            onClick={() => {
                              setModalAccount(acc);
                              setModalAction("freeze");
                            }}
                            className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100 dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300 dark:hover:bg-rose-900/60"
                          >
                            Freeze
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              setModalAccount(acc);
                              setModalAction("unfreeze");
                            }}
                            className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 dark:hover:bg-emerald-900/60"
                          >
                            Unfreeze
                          </button>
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

      <FreezeActionModal
        account={modalAccount}
        action={modalAction}
        onClose={() => {
          setModalAccount(null);
          setModalAction(null);
        }}
        onSuccess={handleModalSuccess}
      />
    </Layout>
  );
}
