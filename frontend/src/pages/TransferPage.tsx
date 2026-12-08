import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { listAccounts } from "../api/accounts";
import { ApiClientError } from "../api/client";
import { createTransfer } from "../api/transfers";
import { ErrorBanner } from "../components/ErrorBanner";
import { Layout } from "../components/Layout";
import type { Account, TransferRequest, TransferResponse } from "../types/api";
import {
  formatDateTime,
  formatUsd,
  generateIdempotencyKey,
  validateAmountInput,
} from "../utils/format";

type DestinationMode = "own" | "number";

export function TransferPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [loadingAccounts, setLoadingAccounts] = useState(true);
  const [loadError, setLoadError] = useState<ApiClientError | string | null>(
    null,
  );

  const [sourceAccountId, setSourceAccountId] = useState("");
  const [destinationMode, setDestinationMode] =
    useState<DestinationMode>("own");
  const [destinationAccountId, setDestinationAccountId] = useState("");
  const [destinationAccountNumber, setDestinationAccountNumber] = useState("");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");

  // Stable Idempotency-Key per transfer attempt; reused on retry, cleared when parameters change or on success.
  const [idempotencyKey, setIdempotencyKey] = useState<string | null>(null);
  const [canRetry, setCanRetry] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<
    ApiClientError | string | null
  >(null);
  const [receipt, setReceipt] = useState<TransferResponse | null>(null);

  const loadAccounts = useCallback(async () => {
    setLoadingAccounts(true);
    setLoadError(null);
    try {
      const res = await listAccounts();
      setAccounts(res.items);
      if (res.items.length > 0) {
        setSourceAccountId((prev) =>
          prev && res.items.some((a) => a.id === prev) ? prev : res.items[0].id,
        );
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setLoadError(err);
      } else {
        setLoadError("Unable to load your accounts.");
      }
    } finally {
      setLoadingAccounts(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const invalidateIdempotency = () => {
    setIdempotencyKey(null);
    setCanRetry(false);
    setSubmitError(null);
  };

  const handleSourceChange = (val: string) => {
    setSourceAccountId(val);
    if (destinationAccountId === val) {
      setDestinationAccountId("");
    }
    invalidateIdempotency();
  };

  const handleDestinationModeChange = (mode: DestinationMode) => {
    setDestinationMode(mode);
    invalidateIdempotency();
  };

  const executeTransfer = async (keyToUse: string) => {
    setSubmitError(null);
    setReceipt(null);

    if (!sourceAccountId) {
      setSubmitError("Please select a source account.");
      return;
    }

    if (destinationMode === "own") {
      if (!destinationAccountId) {
        setSubmitError("Please select a destination account.");
        return;
      }
      if (destinationAccountId === sourceAccountId) {
        setSubmitError("Source and destination accounts must be different.");
        return;
      }
    } else if (!destinationAccountNumber.trim()) {
      setSubmitError("Please enter a destination account number.");
      return;
    }

    const amountErr = validateAmountInput(amount);
    if (amountErr) {
      setSubmitError(amountErr);
      return;
    }

    const trimmedDesc = description.trim();
    if (trimmedDesc.length > 255) {
      setSubmitError("Description must be 255 characters or fewer.");
      return;
    }

    const payload: TransferRequest = {
      source_account_id: sourceAccountId,
      amount: amount.trim(),
      ...(destinationMode === "own"
        ? { destination_account_id: destinationAccountId }
        : { destination_account_number: destinationAccountNumber.trim() }),
      ...(trimmedDesc ? { description: trimmedDesc } : {}),
    };

    setSubmitting(true);
    try {
      const response = await createTransfer(payload, keyToUse);
      setReceipt(response);
      setIdempotencyKey(null);
      setCanRetry(false);
      setAmount("");
      setDescription("");
      await loadAccounts();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setSubmitError(err);
        // Preserve the same Idempotency-Key so transient network or 5xx errors can be safely retried
        setCanRetry(err.isNetworkError || err.status >= 500);
      } else {
        setSubmitError("Transfer request failed.");
        setCanRetry(true);
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const activeKey = idempotencyKey ?? generateIdempotencyKey();
    if (!idempotencyKey) {
      setIdempotencyKey(activeKey);
    }
    await executeTransfer(activeKey);
  };

  const handleRetrySameRequest = async () => {
    const activeKey = idempotencyKey ?? generateIdempotencyKey();
    if (!idempotencyKey) {
      setIdempotencyKey(activeKey);
    }
    await executeTransfer(activeKey);
  };

  const otherOwnAccounts = accounts.filter((a) => a.id !== sourceAccountId);
  const selectedSource = accounts.find((a) => a.id === sourceAccountId) ?? null;

  return (
    <Layout>
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              Internal Money Transfer
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Move funds atomically between your accounts or to another Apex
              Bank account.
            </p>
          </div>
          <Link
            to="/dashboard"
            className="text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
          >
            ← Back to Dashboard
          </Link>
        </div>

        <ErrorBanner error={loadError} onDismiss={() => setLoadError(null)} />

        {receipt && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-5 text-sm text-emerald-950 shadow-sm dark:border-emerald-800/80 dark:bg-emerald-950/50 dark:text-emerald-100">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-emerald-900 dark:text-emerald-200">
                Transfer Completed
              </h2>
              {receipt.idempotent_replay && (
                <span className="rounded-full border border-emerald-300 bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800 dark:border-emerald-700 dark:bg-emerald-900/70 dark:text-emerald-200">
                  Idempotent Replay
                </span>
              )}
            </div>
            <dl className="mt-3 grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
              <div>
                <dt className="text-emerald-700 dark:text-emerald-300">
                  Transfer ID
                </dt>
                <dd className="font-mono font-medium">{receipt.transfer.id}</dd>
              </div>
              <div>
                <dt className="text-emerald-700 dark:text-emerald-300">
                  Amount
                </dt>
                <dd className="font-semibold tabular-nums">
                  {formatUsd(receipt.transfer.amount)}{" "}
                  {receipt.transfer.currency}
                </dd>
              </div>
              <div>
                <dt className="text-emerald-700 dark:text-emerald-300">
                  From Account
                </dt>
                <dd className="font-mono font-medium">
                  {receipt.transfer.source_account_number}
                </dd>
              </div>
              <div>
                <dt className="text-emerald-700 dark:text-emerald-300">
                  To Account
                </dt>
                <dd className="font-mono font-medium">
                  {receipt.transfer.destination_account_number}
                </dd>
              </div>
              <div>
                <dt className="text-emerald-700 dark:text-emerald-300">
                  Source Balance After
                </dt>
                <dd className="font-semibold tabular-nums">
                  {formatUsd(receipt.transfer.source_balance_after)}
                </dd>
              </div>
              <div>
                <dt className="text-emerald-700 dark:text-emerald-300">
                  Completed At
                </dt>
                <dd>{formatDateTime(receipt.transfer.created_at)}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-emerald-700 dark:text-emerald-300">
                  Idempotency-Key
                </dt>
                <dd className="font-mono">{receipt.idempotency_key}</dd>
              </div>
            </dl>
          </div>
        )}

        {loadingAccounts ? (
          <div className="h-64 animate-pulse rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900" />
        ) : accounts.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
            You need at least one bank account to initiate a transfer.{" "}
            <Link
              to="/dashboard"
              className="font-medium text-slate-900 underline dark:text-slate-100"
            >
              Go to Dashboard
            </Link>
            .
          </div>
        ) : (
          <form
            onSubmit={handleSubmit}
            className="space-y-5 rounded-lg border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <ErrorBanner
              error={submitError}
              onDismiss={() => setSubmitError(null)}
            />

            {canRetry && idempotencyKey && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/50 dark:text-amber-200">
                <div>
                  <p className="font-medium">
                    Safe Retry Available — reusing Idempotency-Key:
                  </p>
                  <p className="mt-0.5 font-mono text-[11px]">
                    {idempotencyKey}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleRetrySameRequest}
                  disabled={submitting}
                  className="rounded-md bg-amber-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-800 disabled:opacity-50 dark:bg-amber-500 dark:text-slate-950 dark:hover:bg-amber-400"
                >
                  {submitting ? "Retrying..." : "Retry Same Request"}
                </button>
              </div>
            )}

            <div>
              <label
                htmlFor="transfer-source"
                className="block text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Source Account
              </label>
              <select
                id="transfer-source"
                value={sourceAccountId}
                onChange={(e) => handleSourceChange(e.target.value)}
                className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
              >
                {accounts.map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.account_number} — {acc.nickname || acc.account_type} (
                    {formatUsd(acc.balance)})
                    {acc.status === "frozen" ? " [FROZEN]" : ""}
                  </option>
                ))}
              </select>
              {selectedSource?.status === "frozen" && (
                <p className="mt-1 text-xs text-rose-600 dark:text-rose-400">
                  Selected source account is currently frozen and cannot send
                  transfers.
                </p>
              )}
            </div>

            <div>
              <span className="block text-sm font-medium text-slate-700 dark:text-slate-300">
                Destination Type
              </span>
              <div className="mt-1.5 grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => handleDestinationModeChange("own")}
                  className={`rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                    destinationMode === "own"
                      ? "border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                  }`}
                >
                  My Other Account
                </button>
                <button
                  type="button"
                  onClick={() => handleDestinationModeChange("number")}
                  className={`rounded-md border px-3 py-2 text-sm font-medium transition-colors ${
                    destinationMode === "number"
                      ? "border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                  }`}
                >
                  By Account Number
                </button>
              </div>
            </div>

            {destinationMode === "own" ? (
              <div>
                <label
                  htmlFor="transfer-dest-id"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Destination Account
                </label>
                {otherOwnAccounts.length === 0 ? (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    You only have one account. Switch to &ldquo;By Account
                    Number&rdquo; to transfer to another customer&apos;s
                    account.
                  </p>
                ) : (
                  <select
                    id="transfer-dest-id"
                    value={destinationAccountId}
                    onChange={(e) => {
                      setDestinationAccountId(e.target.value);
                      invalidateIdempotency();
                    }}
                    className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                  >
                    <option value="">Select destination account...</option>
                    {otherOwnAccounts.map((acc) => (
                      <option key={acc.id} value={acc.id}>
                        {acc.account_number} —{" "}
                        {acc.nickname || acc.account_type} (
                        {formatUsd(acc.balance)})
                        {acc.status === "frozen" ? " [FROZEN]" : ""}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            ) : (
              <div>
                <label
                  htmlFor="transfer-dest-number"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Destination Account Number
                </label>
                <input
                  id="transfer-dest-number"
                  type="text"
                  value={destinationAccountNumber}
                  onChange={(e) => {
                    setDestinationAccountNumber(e.target.value);
                    invalidateIdempotency();
                  }}
                  placeholder="e.g., ACC-10000002"
                  className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 font-mono text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                />
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="transfer-amount"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Amount (USD)
                </label>
                <div className="relative mt-1">
                  <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-sm text-slate-500 dark:text-slate-400">
                    $
                  </span>
                  <input
                    id="transfer-amount"
                    type="text"
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => {
                      setAmount(e.target.value);
                      invalidateIdempotency();
                    }}
                    placeholder="0.00"
                    className="block w-full rounded-md border border-slate-300 bg-white py-2 pl-7 pr-3 text-sm tabular-nums text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="transfer-desc"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Description{" "}
                  <span className="font-normal text-slate-500 dark:text-slate-400">
                    (optional)
                  </span>
                </label>
                <input
                  id="transfer-desc"
                  type="text"
                  maxLength={255}
                  value={description}
                  onChange={(e) => {
                    setDescription(e.target.value);
                    invalidateIdempotency();
                  }}
                  placeholder="e.g., Monthly savings"
                  className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                />
              </div>
            </div>

            {idempotencyKey && (
              <div className="rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
                Active Idempotency-Key:{" "}
                <span className="font-mono text-slate-700 dark:text-slate-200">
                  {idempotencyKey}
                </span>
              </div>
            )}

            <div className="flex justify-end border-t border-slate-200 pt-4 dark:border-slate-800">
              <button
                type="submit"
                disabled={submitting}
                className="rounded-md bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
              >
                {submitting ? "Sending Transfer..." : "Send Transfer"}
              </button>
            </div>
          </form>
        )}
      </div>
    </Layout>
  );
}
