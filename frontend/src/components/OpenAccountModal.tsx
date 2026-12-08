import { useState, type FormEvent } from "react";
import { createAccount } from "../api/accounts";
import { ApiClientError } from "../api/client";
import type { Account, AccountType } from "../types/api";
import { ErrorBanner } from "./ErrorBanner";

interface OpenAccountModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: (account: Account) => void;
}

export function OpenAccountModal({
  isOpen,
  onClose,
  onSuccess,
}: OpenAccountModalProps) {
  const [accountType, setAccountType] = useState<AccountType>("checking");
  const [nickname, setNickname] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<ApiClientError | string | null>(null);

  if (!isOpen) {
    return null;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedNickname = nickname.trim();
    if (trimmedNickname.length > 64) {
      setError("Nickname must be 64 characters or fewer.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await createAccount({
        account_type: accountType,
        nickname: trimmedNickname ? trimmedNickname : null,
      });
      setAccountType("checking");
      setNickname("");
      onSuccess(created);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError("Failed to open account.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 dark:bg-black/70"
      role="dialog"
      aria-modal="true"
      aria-labelledby="open-account-title"
    >
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
          <h2
            id="open-account-title"
            className="text-lg font-semibold text-slate-900 dark:text-slate-100"
          >
            Open New Bank Account
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-700 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          <div>
            <label
              htmlFor="account-type"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Account Type
            </label>
            <select
              id="account-type"
              value={accountType}
              onChange={(e) => setAccountType(e.target.value as AccountType)}
              className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
            >
              <option value="checking">Checking Account</option>
              <option value="savings">Savings Account</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="account-nickname"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Nickname{" "}
              <span className="font-normal text-slate-500 dark:text-slate-400">
                (optional)
              </span>
            </label>
            <input
              id="account-nickname"
              type="text"
              maxLength={64}
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="e.g., Daily Spending or Emergency Fund"
              className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
            />
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Maximum 64 characters. New accounts start with a $0.00 USD
              balance.
            </p>
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-200 pt-4 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
            >
              {submitting ? "Opening..." : "Open Account"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
