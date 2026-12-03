"use client";

import { useState, type ReactNode } from "react";
import { actions, button, feedback, primary, stack } from "../ui";

export default function PreviewForm({
  children,
  save,
  connectionTest = false,
}: {
  children: ReactNode;
  save: string;
  connectionTest?: boolean;
}) {
  const [status, setStatus] = useState("");
  return (
    <form
      className={stack}
      onInput={() => setStatus("")}
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const password = form.elements.namedItem("password");
        if (password instanceof HTMLInputElement) password.value = "";
        const submitter = (event.nativeEvent as SubmitEvent).submitter;
        setStatus(
          submitter?.getAttribute("value") === "test"
            ? "Base URL format is valid. The connection test was simulated."
            : "Saved for this preview.",
        );
      }}
    >
      {children}
      <div className={actions}>
        <button className={primary} type="submit">
          {save}
        </button>
        {connectionTest && (
          <button className={button} type="submit" value="test">
            Test connection
          </button>
        )}
      </div>
      {status && (
        <p role="status" className={feedback}>
          {status}
        </p>
      )}
    </form>
  );
}
