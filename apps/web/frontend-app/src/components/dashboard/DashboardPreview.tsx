import Dashboard from "./Dashboard";
import type { Scope } from "./report";

export default function DashboardPreview({
  detail,
  scope,
}: {
  detail?: string;
  scope: Scope;
}) {
  return (
    <Dashboard
      initialDetail={detail}
      initialFilters={scope}
      patterns={[
        {
          id: "payments",
          priority: "P1",
          service: "payment-api",
          message: "All critical service replicas unavailable",
          reason: "Demo rule matched a critical availability event.",
          counts: [0, 0, 0, 0, 0, 2, 12, 31, 40, 28, 10, 3],
        },
        {
          id: "auth",
          priority: "P2",
          service: "auth-gateway",
          message: "Upstream connection refused",
          reason: "Repeated upstream connection failures.",
          counts: [0, 3, 1, 3, 5, 10, 15, 22, 25, 14, 7, 2],
        },
        {
          id: "orders-timeout",
          priority: "P2",
          service: "order-service",
          message: "Database query timed out",
          reason: "Repeated database timeouts in the sample window.",
          counts: [2, 3, 2, 4, 2, 3, 6, 9, 14, 12, 7, 4],
        },
        {
          id: "orders-retry",
          priority: "P3",
          service: "order-service",
          message: "Queue retry scheduled",
          reason: "A recoverable retry was recorded.",
          counts: [2, 5, 3, 6, 7, 5, 7, 12, 10, 4, 6, 4],
        },
        {
          id: "health",
          priority: "P4",
          service: "payment-api",
          message: "Health check completed",
          reason: "Successful health check event.",
          counts: [15, 22, 17, 25, 19, 19, 20, 24, 22, 25, 27, 21],
        },
      ]}
    />
  );
}
