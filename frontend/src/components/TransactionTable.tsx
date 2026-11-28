import type { Transaction, TransactionType } from "../types/api";
import { formatDateTime, formatUsd } from "../utils/format";

interface TransactionTableProps {
  transactions: Transaction[];
}

const TYPE_LABELS: Record<
  TransactionType,
  { label: string; badgeClass: string; isCredit: boolean }
> = {
  deposit: {
    label: "Deposit",
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-700",
    isCredit: true,
  },
  withdrawal: {
    label: "Withdrawal",
    badgeClass: "border-rose-200 bg-rose-50 text-rose-700",
    isCredit: false,
  },
  transfer_in: {
    label: "Transfer In",
    badgeClass: "border-sky-200 bg-sky-50 text-sky-700",
    isCredit: true,
  },
  transfer_out: {
    label: "Transfer Out",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
    isCredit: false,
  },
};

export function TransactionTable({ transactions }: TransactionTableProps) {
  if (transactions.length === 0) {
    return (
      <div className="px-4 py-10 text-center text-sm text-slate-500">
        No transactions found matching your criteria.
      </div>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
          <tr>
            <th className="px-4 py-3">Date (Local)</th>
            <th className="px-4 py-3">Type</th>
            <th className="px-4 py-3">Description / Counterparty</th>
            <th className="px-4 py-3 text-right">Amount</th>
            <th className="px-4 py-3 text-right">Balance After</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 bg-white">
          {transactions.map((tx) => {
            const meta = TYPE_LABELS[tx.transaction_type];
            return (
              <tr key={tx.id} className="hover:bg-slate-50/70">
                <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                  {formatDateTime(tx.created_at)}
                </td>
                <td className="whitespace-nowrap px-4 py-3">
                  <span
                    className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.badgeClass}`}
                  >
                    {meta.label}
                  </span>
                </td>
                <td className="px-4 py-3 text-slate-700">
                  <div>
                    {tx.description || (
                      <span className="text-slate-400">—</span>
                    )}
                  </div>
                  {tx.counterparty_account_number && (
                    <div className="mt-0.5 font-mono text-xs text-slate-500">
                      Counterparty: {tx.counterparty_account_number}
                    </div>
                  )}
                </td>
                <td
                  className={`whitespace-nowrap px-4 py-3 text-right font-medium tabular-nums ${
                    meta.isCredit ? "text-emerald-700" : "text-slate-900"
                  }`}
                >
                  {meta.isCredit ? "+" : "-"}
                  {formatUsd(tx.amount)}
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-right font-medium tabular-nums text-slate-900">
                  {formatUsd(tx.balance_after)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
