import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listAccounts } from "../api/accounts";
import { ApiClientError } from "../api/client";
import { ErrorBanner } from "../components/ErrorBanner";
import { Layout } from "../components/Layout";
import { OpenAccountModal } from "../components/OpenAccountModal";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { Account } from "../types/api";
import { formatDateTime, formatUsd } from "../utils/format";

export function DashboardPage() {
  const { user } = useAuth();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiClientError | string | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listAccounts();
      setAccounts(res.items);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError("Unable to load your accounts.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const handleAccountCreated = (newAccount: Account) => {
    setAccounts((prev) => [newAccount, ...prev]);
    setIsModalOpen(false);
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              Your Bank Accounts
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Manage checking and savings accounts, balances, and recent
              activity.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Link
              to="/transfers"
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              Transfer Funds
            </Link>
            <button
              type="button"
              onClick={() => setIsModalOpen(true)}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
            >
              + Open Account
            </button>
          </div>
        </div>

        {user && (
          <section
            aria-label="Customer Profile"
            className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Profile Details
            </h2>
            <dl className="mt-3 grid gap-4 sm:grid-cols-3">
              <div>
                <dt className="text-xs text-slate-500 dark:text-slate-400">
                  Full Name
                </dt>
                <dd className="mt-0.5 text-sm font-medium text-slate-900 dark:text-slate-100">
                  {user.full_name}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500 dark:text-slate-400">
                  Email
                </dt>
                <dd className="mt-0.5 text-sm font-medium text-slate-900 dark:text-slate-100">
                  {user.email}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500 dark:text-slate-400">
                  Date of Birth
                </dt>
                <dd
                  className={`mt-0.5 text-sm font-medium ${
                    user.date_of_birth
                      ? "tabular-nums text-slate-900 dark:text-slate-100"
                      : "text-slate-500 dark:text-slate-400"
                  }`}
                >
                  {user.date_of_birth ?? "Not provided"}
                </dd>
              </div>
            </dl>
          </section>
        )}

        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2].map((n) => (
              <div
                key={n}
                className="h-44 animate-pulse rounded-lg border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              />
            ))}
          </div>
        ) : accounts.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center dark:border-slate-700 dark:bg-slate-900">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              No bank accounts yet
            </h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Open a checking or savings account to make deposits and transfers.
            </p>
            <button
              type="button"
              onClick={() => setIsModalOpen(true)}
              className="mt-4 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
            >
              Open Your First Account
            </button>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {accounts.map((acc) => (
              <div
                key={acc.id}
                className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                        {acc.account_type}
                      </span>
                      <h2 className="mt-0.5 text-base font-semibold text-slate-900 dark:text-slate-100">
                        {acc.nickname ||
                          `${acc.account_type === "checking" ? "Checking" : "Savings"} Account`}
                      </h2>
                    </div>
                    <StatusBadge status={acc.status} />
                  </div>

                  <p className="mt-1 font-mono text-xs text-slate-500 dark:text-slate-400">
                    {acc.account_number}
                  </p>

                  <div className="mt-5">
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Available Balance ({acc.currency})
                    </p>
                    <p className="mt-0.5 text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-100">
                      {formatUsd(acc.balance)}
                    </p>
                  </div>
                </div>

                <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-3 dark:border-slate-800">
                  <span className="text-xs text-slate-400 dark:text-slate-500">
                    Opened {formatDateTime(acc.created_at).split(",")[0]}
                  </span>
                  <Link
                    to={`/accounts/${acc.id}`}
                    className="text-sm font-medium text-slate-900 hover:underline dark:text-slate-100"
                  >
                    View Details →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <OpenAccountModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSuccess={handleAccountCreated}
      />
    </Layout>
  );
}
