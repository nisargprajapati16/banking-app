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
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="open-account-title"
    >
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-lg">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3">
          <h2
            id="open-account-title"
            className="text-lg font-semibold text-slate-900"
          >
            Open New Bank Account
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-700"
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          <div>
            <label
              htmlFor="account-type"
              className="block text-sm font-medium text-slate-700"
            >
              Account Type
            </label>
            <select
              id="account-type"
              value={accountType}
              onChange={(e) => setAccountType(e.target.value as AccountType)}
              className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            >
              <option value="checking">Checking Account</option>
              <option value="savings">Savings Account</option>
              <option value="current">Current Account</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="account-nickname"
              className="block text-sm font-medium text-slate-700"
            >
              Nickname{" "}
              <span className="font-normal text-slate-500">(optional)</span>
            </label>
            <input
              id="account-nickname"
              type="text"
              maxLength={64}
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="e.g., Daily Spending or Emergency Fund"
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900"
            />
            <p className="mt-1 text-xs text-slate-500">
              Maximum 64 characters. New accounts start with a $0.00 USD
              balance.
            </p>
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {submitting ? "Opening..." : "Open Account"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
