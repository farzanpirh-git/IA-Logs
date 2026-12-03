import AlertsWorkspace from "@/components/alerts/AlertsWorkspace";
import { PageTitle } from "@/components/ui";

export default async function AlertsPage({
  searchParams,
}: PageProps<"/alerts">) {
  const { pattern } = await searchParams;
  return (
    <>
      <PageTitle title="Alerts & Issues">
        Manage template alert policies, recipients, and issue resolutions.
      </PageTitle>
      <AlertsWorkspace
        key={typeof pattern === "string" ? pattern : ""}
        initial={typeof pattern === "string" ? pattern : undefined}
      />
    </>
  );
}
