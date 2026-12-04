"use client";

import { getAlertRecipients, getAlertRules } from "@/services/alerts.service";
import { ReadState, useRead } from "../ReadState";
import { columns, stack } from "../ui";
import AlertRules from "./AlertRules";
import IssueHistory from "./IssueHistory";
import Recipients from "./Recipients";

export default function AlertsWorkspace({ initial }: { initial?: string }) {
  const rules = useRead("rules", getAlertRules);
  const recipients = useRead("recipients", getAlertRecipients);
  return (
    <div className={columns}>
      <div className={stack}>
        {rules.data ? (
          <AlertRules initial={initial} data={rules.data} />
        ) : (
          <ReadState label="alert rules" {...rules} />
        )}
        {recipients.data ? (
          <Recipients recipients={recipients.data} />
        ) : (
          <ReadState label="alert recipients" {...recipients} />
        )}
      </div>
      <IssueHistory showDigests />
    </div>
  );
}
