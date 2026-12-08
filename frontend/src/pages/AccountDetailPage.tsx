import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { getAccount, listAccountTransactions } from "../api/accounts";
import { ApiClientError } from "../api/client";
import { DepositWithdrawForm } from "../components/DepositWithdrawForm";
import { ErrorBanner } from "../components/ErrorBanner";
import { Layout } from "../components/Layout";
import { Pagination } from "../components/Pagination";
import { StatusBadge } from "../components/StatusBadge";
import { TransactionTable } from "../components/TransactionTable";
import type {
  Account,
  DepositWithdrawResponse,
  PaginationMeta,
  Transaction,
  TransactionFilterType,
} from "../types/api";
import { formatDateTime, formatUsd } from "../utils/format";

export function AccountDetailPage() {
  const { accountId } = useParams<{ accountId: string }>();

  const [account, setAccount] = useState<Account | null>(null);
  const [accountError, setAccountError] = useState<
    ApiClientError | string | null
  >(null);
  const [loadingAccount, setLoadingAccount] = useState(true);

  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [pagination, setPagination] = useState<PaginationMeta>({
    page: 1,
    page_size: 15,
    total_count: 0,
    total_pages: 0,
  });
  const [txError, setTxError] = useState<ApiClientError | string | null>(null);
  const [loadingTx, setLoadingTx] = useState(true);

  // Filter inputs
  const [typeFilter, setTypeFilter] = useState<TransactionFilterType | "">("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [appliedFilters, setAppliedFilters] = useState<{
    type: TransactionFilterType | "";
    start_date: string;
    end_date: string;
    page: number;
  }>({
    type: "",
    start_date: "",
    end_date: "",
    page: 1,
  });

  const fetchAccount = useCallback(async () => {
    if (!accountId) return;
    setLoadingAccount(true);
    setAccountError(null);
    try {
      const data = await getAccount(accountId);
      setAccount(data);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setAccountError(err);
      } else {
        setAccountError("Unable to load account details.");
      }
    } finally {
      setLoadingAccount(false);
    }
  }, [accountId]);

  const fetchTransactions = useCallback(async () => {
    if (!accountId) return;
    setLoadingTx(true);
    setTxError(null);
    try {
      const data = await listAccountTransactions(accountId, {
        page: appliedFilters.page,
        page_size: 15,
        type: appliedFilters.type,
        start_date: appliedFilters.start_date || undefined,
        end_date: appliedFilters.end_date || undefined,
      });
      setTransactions(data.items);
      setPagination(data.pagination);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setTxError(err);
      } else {
        setTxError("Unable to load transactions.");
      }
    } finally {
      setLoadingTx(false);
    }
  }, [accountId, appliedFilters]);

  useEffect(() => {
    void fetchAccount();
  }, [fetchAccount]);

  useEffect(() => {
    void fetchTransactions();
  }, [fetchTransactions]);

  const handleDepositWithdrawSuccess = (_res: DepositWithdrawResponse) => {
    void fetchAccount();
    setAppliedFilters((prev) => ({ ...prev, page: 1 }));
  };

  const handleApplyFilters = (e: FormEvent) => {
    e.preventDefault();
    setAppliedFilters({
      type: typeFilter,
      start_date: startDate,
      end_date: endDate,
      page: 1,
    });
  };

  const handleResetFilters = () => {
    setTypeFilter("");
    setStartDate("");
    setEndDate("");
    setAppliedFilters({
      type: "",
      start_date: "",
      end_date: "",
      page: 1,
    });
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <Link
            to="/dashboard"
            className="text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
          >
            ← Back to Accounts
          </Link>
          <Link
            to="/transfers"
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            Transfer Funds
          </Link>
        </div>

        <ErrorBanner error={accountError} />

        {loadingAccount && !account ? (
          <div className="h-36 animate-pulse rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900" />
        ) : account ? (
          <>
            <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-3">
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase tracking-wider text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                      {account.account_type}
                    </span>
                    <StatusBadge status={account.status} />
                  </div>
                  <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
                    {account.nickname ||
                      `${account.account_type === "checking" ? "Checking" : "Savings"} Account`}
                  </h1>
                  <p className="mt-1 font-mono text-sm text-slate-500 dark:text-slate-400">
                    {account.account_number}
                  </p>
                </div>

                <div className="text-left sm:text-right">
                  <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    Current Balance ({account.currency})
                  </p>
                  <p className="mt-1 text-3xl font-bold tabular-nums text-slate-900 dark:text-slate-100">
                    {formatUsd(account.balance)}
                  </p>
                  <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
                    Updated {formatDateTime(account.updated_at)}
                  </p>
                </div>
              </div>
            </div>

            <DepositWithdrawForm
              account={account}
              onSuccess={handleDepositWithdrawSuccess}
            />

            <div className="rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="border-b border-slate-200 p-5 dark:border-slate-800">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Transaction History
                </h2>

                <form
                  onSubmit={handleApplyFilters}
                  className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
                >
                  <div>
                    <label
                      htmlFor="tx-filter-type"
                      className="block text-xs font-medium text-slate-600 dark:text-slate-400"
                    >
                      Type
                    </label>
                    <select
                      id="tx-filter-type"
                      value={typeFilter}
                      onChange={(e) =>
                        setTypeFilter(
                          e.target.value as TransactionFilterType | "",
                        )
                      }
                      className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                    >
                      <option value="">All Types</option>
                      <option value="deposit">Deposit</option>
                      <option value="withdrawal">Withdrawal</option>
                      <option value="transfer">All Transfers</option>
                      <option value="transfer_in">Transfer In</option>
                      <option value="transfer_out">Transfer Out</option>
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="tx-filter-start"
                      className="block text-xs font-medium text-slate-600 dark:text-slate-400"
                    >
                      Start Date
                    </label>
                    <input
                      id="tx-filter-start"
                      type="date"
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="tx-filter-end"
                      className="block text-xs font-medium text-slate-600 dark:text-slate-400"
                    >
                      End Date
                    </label>
                    <input
                      id="tx-filter-end"
                      type="date"
                      value={endDate}
                      onChange={(e) => setEndDate(e.target.value)}
                      className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                    />
                  </div>

                  <div className="flex items-end gap-2">
                    <button
                      type="submit"
                      className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
                    >
                      Filter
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

                {txError && (
                  <div className="mt-4">
                    <ErrorBanner
                      error={txError}
                      onDismiss={() => setTxError(null)}
                    />
                  </div>
                )}
              </div>

              {loadingTx ? (
                <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
                  Loading transactions...
                </div>
              ) : (
                <>
                  <TransactionTable transactions={transactions} />
                  <Pagination
                    pagination={pagination}
                    onPageChange={(page) =>
                      setAppliedFilters((prev) => ({ ...prev, page }))
                    }
                  />
                </>
              )}
            </div>
          </>
        ) : null}
      </div>
    </Layout>
  );
}
