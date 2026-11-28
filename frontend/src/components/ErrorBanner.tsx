import { ApiClientError } from "../api/client";

interface ErrorBannerProps {
  error: ApiClientError | string | null;
  onDismiss?: () => void;
}

export function ErrorBanner({ error, onDismiss }: ErrorBannerProps) {
  if (!error) {
    return null;
  }

  const isClientError = error instanceof ApiClientError;
  const message = isClientError ? error.message : error;
  const code = isClientError ? error.code : null;
  const details = isClientError ? error.details : [];

  return (
    <div
      role="alert"
      className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-rose-950">{message}</span>
            {code && (
              <span className="rounded bg-rose-100 px-1.5 py-0.5 font-mono text-xs text-rose-800">
                {code}
              </span>
            )}
          </div>
          {details.length > 0 && (
            <ul className="list-inside list-disc space-y-0.5 text-xs text-rose-800">
              {details.map((detail, idx) => (
                <li key={`${detail.field ?? "detail"}-${idx}`}>
                  {detail.field ? (
                    <>
                      <span className="font-mono font-medium">
                        {detail.field}
                      </span>
                      :{" "}
                    </>
                  ) : null}
                  {detail.reason}
                </li>
              ))}
            </ul>
          )}
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            className="rounded px-2 py-0.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
            aria-label="Dismiss error"
          >
            Dismiss
          </button>
        )}
      </div>
    </div>
  );
}
