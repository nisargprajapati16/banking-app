import { useState, type FormEvent } from "react";
import { depositToAccount, withdrawFromAccount } from "../api/accounts";
import { ApiClientError } from "../api/client";
import type { Account, DepositWithdrawResponse } from "../types/api";
import { formatUsd, validateAmountInput } from "../utils/format";
import { ErrorBanner } from "./ErrorBanner";

interface DepositWithdrawFormProps {
  account: Account;
  onSuccess: (response: DepositWithdrawResponse) => void;
}

type OperationMode = "deposit" | "withdraw";

export function DepositWithdrawForm({
  account,
  onSuccess,
}: DepositWithdrawFormProps) {
  const [mode, setMode] = useState<OperationMode>("deposit");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<ApiClientError | string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const isFrozen = account.status === "frozen";

  const handleModeChange = (nextMode: OperationMode) => {
    setMode(nextMode);
    setError(null);
    setSuccessMsg(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);

    if (isFrozen) {
      setError(
        "This account is frozen. Deposits and withdrawals are disabled.",
      );
      return;
    }

    const amountErr = validateAmountInput(amount);
    if (amountErr) {
      setError(amountErr);
      return;
    }

    const trimmedDesc = description.trim();
    if (trimmedDesc.length > 255) {
      setError("Description must be 255 characters or fewer.");
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        amount: amount.trim(),
        ...(trimmedDesc ? { description: trimmedDesc } : {}),
      };
      const result =
        mode === "deposit"
          ? await depositToAccount(account.id, payload)
          : await withdrawFromAccount(account.id, payload);

      setAmount("");
      setDescription("");
      setSuccessMsg(
        `${mode === "deposit" ? "Deposit" : "Withdrawal"} of ${formatUsd(
          result.transaction.amount,
        )} succeeded. Updated balance: ${formatUsd(result.account.balance)}.`,
      );
      onSuccess(result);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err);
      } else {
        setError("Transaction failed. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3 dark:border-slate-800">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Deposit / Withdraw Funds
        </h2>
        <div className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-700 dark:bg-slate-800">
          <button
            type="button"
            onClick={() => handleModeChange("deposit")}
            className={`rounded px-3 py-1 text-xs font-medium transition-colors ${
              mode === "deposit"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-950 dark:text-slate-100"
                : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
            }`}
          >
            Deposit
          </button>
          <button
            type="button"
            onClick={() => handleModeChange("withdraw")}
            className={`rounded px-3 py-1 text-xs font-medium transition-colors ${
              mode === "withdraw"
                ? "bg-white text-slate-900 shadow-sm dark:bg-slate-950 dark:text-slate-100"
                : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
            }`}
          >
            Withdraw
          </button>
        </div>
      </div>

      {isFrozen && (
        <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/50 dark:text-amber-200">
          This account is currently{" "}
          <span className="font-semibold">frozen</span>. Deposits and
          withdrawals are disabled until an administrator unfreezes it.
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {successMsg && (
          <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900 dark:border-emerald-800/80 dark:bg-emerald-950/50 dark:text-emerald-200">
            {successMsg}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="dw-amount"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Amount (USD)
            </label>
            <div className="relative mt-1">
              <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-sm text-slate-500 dark:text-slate-400">
                $
              </span>
              <input
                id="dw-amount"
                type="text"
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                disabled={isFrozen || submitting}
                placeholder="0.00"
                className="block w-full rounded-md border border-slate-300 bg-white py-2 pl-7 pr-3 text-sm tabular-nums text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 disabled:bg-slate-100 disabled:text-slate-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300 dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="dw-description"
              className="block text-sm font-medium text-slate-700 dark:text-slate-300"
            >
              Description{" "}
              <span className="font-normal text-slate-500 dark:text-slate-400">
                (optional)
              </span>
            </label>
            <input
              id="dw-description"
              type="text"
              maxLength={255}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={isFrozen || submitting}
              placeholder={
                mode === "deposit" ? "e.g., Paycheck" : "e.g., ATM Cash"
              }
              className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 disabled:bg-slate-100 disabled:text-slate-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300 dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
            />
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={isFrozen || submitting}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
          >
            {submitting
              ? "Processing..."
              : mode === "deposit"
                ? "Submit Deposit"
                : "Submit Withdrawal"}
          </button>
        </div>
      </form>
    </div>
  );
}
