import type { AccountType } from "../types/api";

const ACCOUNT_TYPE_LABELS: Record<AccountType, string> = {
  checking: "Checking",
  savings: "Savings",
  current: "Current",
};

/**
 * Maps an API account_type enum value to its display label.
 */
export function formatAccountTypeLabel(accountType: AccountType): string {
  return ACCOUNT_TYPE_LABELS[accountType] ?? accountType;
}

/**
 * Formats a backend-returned decimal USD string directly with a `$` prefix
 * without converting through JS floating-point Number arithmetic.
 */
export function formatUsd(amount: string | null | undefined): string {
  if (!amount) {
    return "$0.00";
  }
  return `$${amount}`;
}

/**
 * Formats an ISO-8601 UTC timestamp into a readable local date/time string.
 */
export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/**
 * Validates that a user-entered monetary amount string has a positive value
 * and at most 2 decimal places (without floating-point conversion).
 */
export function validateAmountInput(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) {
    return "Amount is required.";
  }
  if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) {
    return "Enter a valid positive amount with up to 2 decimal places (e.g., 50.25).";
  }
  const normalized = trimmed.replace(/^0+/, "");
  if (!normalized || normalized === "." || /^0*\.0{1,2}$/.test(trimmed)) {
    return "Amount must be greater than 0.00.";
  }
  return null;
}

/**
 * Generates a unique UUID v4 string for Idempotency-Key headers.
 */
export function generateIdempotencyKey(): string {
  if (
    typeof crypto !== "undefined" &&
    typeof crypto.randomUUID === "function"
  ) {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}
