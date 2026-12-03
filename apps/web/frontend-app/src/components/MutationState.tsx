"use client";

import { useRef, useState, type ButtonHTMLAttributes } from "react";
import { button, primary } from "./ui";

export function useMutation() {
  const running = useRef(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function run(action: () => Promise<string | void>) {
    if (running.current) return;
    running.current = true;
    setPending(true);
    setError("");
    setMessage("");
    try {
      setMessage((await action()) ?? "");
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message || "Something went wrong."
          : "Something went wrong.",
      );
    } finally {
      running.current = false;
      setPending(false);
    }
  }

  function clear() {
    setError("");
    setMessage("");
  }

  return { run, pending, error, message, clear };
}

export function MutationButton({
  pending,
  secondary,
  disabled,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  pending?: boolean;
  secondary?: boolean;
}) {
  return (
    <button
      {...props}
      disabled={disabled || pending}
      className={secondary ? button : primary}
    >
      {pending && (
        <span
          aria-hidden="true"
          className="mr-2 size-4 rounded-full border-2 border-current border-r-transparent motion-safe:animate-spin"
        />
      )}
      {children}
    </button>
  );
}

export function MutationFeedback({
  error,
  message,
}: {
  error: string;
  message: string;
}) {
  if (error)
    return (
      <p role="alert" className="text-sm text-[#9d2146]">
        {error}
      </p>
    );
  if (message)
    return (
      <p role="status" className="text-sm text-[#235e4b]">
        {message}
      </p>
    );
  return null;
}
