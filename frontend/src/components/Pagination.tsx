import type { PaginationMeta } from "../types/api";

interface PaginationProps {
  pagination: PaginationMeta;
  onPageChange: (page: number) => void;
}

export function Pagination({ pagination, onPageChange }: PaginationProps) {
  const { page, total_count, total_pages } = pagination;
  const safeTotalPages = total_pages === 0 ? 1 : total_pages;

  return (
    <div className="flex flex-col items-center justify-between gap-3 border-t border-slate-200 px-4 py-3 text-sm text-slate-600 dark:border-slate-800 dark:text-slate-400 sm:flex-row">
      <p className="tabular-nums">
        Page{" "}
        <span className="font-medium text-slate-900 dark:text-slate-100">
          {page}
        </span>{" "}
        of{" "}
        <span className="font-medium text-slate-900 dark:text-slate-100">
          {safeTotalPages}
        </span>{" "}
        (
        <span className="font-medium text-slate-900 dark:text-slate-100">
          {total_count}
        </span>{" "}
        total)
      </p>
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          Previous
        </button>
        <button
          type="button"
          disabled={page >= total_pages || total_pages === 0}
          onClick={() => onPageChange(page + 1)}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          Next
        </button>
      </div>
    </div>
  );
}
