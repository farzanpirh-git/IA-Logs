"use client";

import { useEffect, useEffectEvent, useState, type ReactNode } from "react";
import { button, card, pad } from "./ui";

type Result<T> = { data: T; error?: never } | { data?: never; error: string };

export function useRead<T>(key: string | null, load: () => Promise<T>) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{
    key: string;
    attempt: number;
    value: Result<T>;
  }>();
  const run = useEffectEvent(load);
  useEffect(() => {
    if (key === null) return;
    let active = true;
    run().then(
      (data) => {
        if (active) setResult({ key, attempt, value: { data } });
      },
      (error: unknown) => {
        if (active)
          setResult({
            key,
            attempt,
            value: {
              error:
                error instanceof Error
                  ? error.message || "Could not load the data."
                  : "Could not load the data.",
            },
          });
      },
    );
    return () => {
      active = false;
    };
  }, [key, attempt]);

  const value =
    key !== null && result?.key === key && result.attempt === attempt
      ? result.value
      : undefined;
  return {
    data: value?.data,
    error: value?.error,
    retry: () => setAttempt((current) => current + 1),
  };
}

export function ReadState({
  label,
  error,
  retry,
}: {
  label: string;
  error?: string;
  retry: () => void;
}) {
  return (
    <div className={card + " " + pad}>
      {error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3"
        >
          <p>
            Could not load {label}. <span className="text-muted">{error}</span>
          </p>
          <button type="button" className={button} onClick={retry}>
            Retry
          </button>
        </div>
      ) : (
        <div role="status" className="flex items-center gap-2 text-muted">
          <span
            aria-hidden="true"
            className="size-4 rounded-full border-2 border-line border-t-brand motion-safe:animate-spin"
          />
          Loading {label}…
        </div>
      )}
    </div>
  );
}

export function PageControls({
  page,
  pageSize,
  total,
  change,
}: {
  page: number;
  pageSize: number;
  total: number;
  change: (page: number) => void;
}): ReactNode {
  if (total <= pageSize) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 p-3">
      <button
        type="button"
        className={button}
        disabled={page <= 1}
        onClick={() => change(page - 1)}
      >
        Previous page
      </button>
      <small className="text-muted">
        Page {page} of {Math.ceil(total / pageSize)}
      </small>
      <button
        type="button"
        className={button}
        disabled={page * pageSize >= total}
        onClick={() => change(page + 1)}
      >
        Next page
      </button>
    </div>
  );
}
