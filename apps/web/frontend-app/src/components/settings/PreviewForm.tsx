"use client";

import type { ReactNode } from "react";
import { actions, button, primary, stack } from "../ui";

export default function PreviewForm({
  children,
  save,
  connectionTest = false,
}: {
  children: ReactNode;
  save: string;
  connectionTest?: boolean;
}) {
  return (
    <form className={stack} onSubmit={(event) => event.preventDefault()}>
      {children}
      <div className={actions}>
        <button className={primary} type="submit" disabled>
          {save}
        </button>
        {connectionTest && (
          <button className={button} type="button" disabled>
            Test connection
          </button>
        )}
      </div>
    </form>
  );
}
