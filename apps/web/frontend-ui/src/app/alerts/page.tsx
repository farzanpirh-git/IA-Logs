import AlertRules from "@/components/alerts/AlertRules";
import IssueHistory from "@/components/alerts/IssueHistory";
import Recipients from "@/components/alerts/Recipients";
import { columns, PageTitle, stack } from "@/components/ui";

export default async function AlertsPage({
  searchParams,
}: PageProps<"/alerts">) {
  const { pattern } = await searchParams;
  return (
    <>
      <PageTitle title="Alerts & Issues">
        Manage template alert policies, recipients, and issue resolutions.
      </PageTitle>
      <div className={columns}>
        <div className={stack}>
          <AlertRules
            initial={typeof pattern === "string" ? pattern : undefined}
            templates={[
              {
                id: "payments",
                label:
                  "P1 · payment-api · All critical service replicas unavailable",
                peak: 40,
              },
              {
                id: "auth",
                label: "P2 · auth-gateway · Upstream connection refused",
                peak: 25,
              },
              {
                id: "orders-timeout",
                label: "P2 · order-service · Database query timed out",
                peak: 14,
              },
              {
                id: "orders-retry",
                label: "P3 · order-service · Queue retry scheduled",
                peak: 12,
              },
              {
                id: "health",
                label: "P4 · payment-api · Health check completed",
                peak: 27,
              },
            ]}
          />
          <Recipients
            initial={["oncall@example.test", "sre-team@example.test"]}
          />
        </div>
        <IssueHistory />
      </div>
    </>
  );
}
