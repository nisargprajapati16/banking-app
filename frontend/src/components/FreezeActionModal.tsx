import { useEffect, useState, type FormEvent } from "react";
import { freezeAccount, unfreezeAccount } from "../api/admin";
import { ApiClientError } from "../api/client";
import type { AdminAccount } from "../types/api";
import { formatUsd } from "../utils/format";
import { ErrorBanner } from "./ErrorBanner";

interface FreezeActionModalProps {
  account: AdminAccount | null;
  action: "freeze" | "unfreeze" | null;
  onClose: () => void;
  onSuccess: (updatedAccount: AdminAccount) => void;
}

export function FreezeActionModal({
  account,
  action,
  onClose,
  onSuccess,
}: FreezeActionModalProps) {
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<ApiClientError | string | null>(null);

  useEffect(() => {
    setReason("");
    setError(null);
  }, [account?.id, action]);

  if (!account || !action) {
    return null;
  }

  const isFreeze = action === "freeze";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmed = reason.trim();
    if (trimmed.length < 3 || trimmed.length > 255) {
      setError("Reason must be between 3 and 255 characters.");
      return;
    }

    setSubmitting(true);
    try {
      const updated = isFreeze
        ? await freezeAccount(account.id, { reason: trimmed })
        : await unfreezeAccount(account.id, { reason: trimmed });
      onSuccess(updated);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError(`Failed to ${action} account.`);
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
      aria-labelledby="freeze-modal-title"
    >
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-lg dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
          <h2
            id="freeze-modal-title"
            className="text-lg font-semibold text-slate-900 dark:text-slate-100"
          >
            {isFreeze ? "Freeze Account" : "Unfreeze Account"}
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

        <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-800 dark:bg-slate-800/60">
          <div className="flex items-center justify-between">
            <span className="font-mono font-medium text-slate-900 dark:text-slate-100">
              {account.account_number}
            </span>
            <span className="font-medium tabular-nums text-slate-900 dark:text-slate-100">
              {formatUsd(account.balance)}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Owner: {account.owner.full_name} ({account.owner.email})
          </p>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          <div>
            <label
              htmlFor="freeze-reason"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Reason{" "}
              <span className="text-rose-600 dark:text-rose-400">*</span>
            </label>
            <textarea
              id="freeze-reason"
              rows={3}
              maxLength={255}
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={
                isFreeze
                  ? "e.g., Suspected unauthorized activity"
                  : "e.g., Customer identity verified"
              }
              className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
            />
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Required (3–255 characters). Recorded in the immutable audit log.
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
              className={`rounded-md px-4 py-2 text-sm font-medium text-white disabled:opacity-50 ${
                isFreeze
                  ? "bg-rose-600 hover:bg-rose-700 dark:bg-rose-600 dark:hover:bg-rose-500"
                  : "bg-emerald-600 hover:bg-emerald-700 dark:bg-emerald-600 dark:hover:bg-emerald-500"
              }`}
            >
              {submitting
                ? "Submitting..."
                : isFreeze
                  ? "Confirm Freeze"
                  : "Confirm Unfreeze"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
