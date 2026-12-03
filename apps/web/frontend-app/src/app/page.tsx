import DashboardPreview from "@/components/dashboard/DashboardPreview";
import { initialScope } from "@/components/dashboard/report";
import { PageTitle } from "@/components/ui";

export default async function Home({ searchParams }: PageProps<"/">) {
  const query = await searchParams;
  const scope = { ...initialScope };
  for (const key of Object.keys(scope) as (keyof typeof scope)[]) {
    const value = query[key];
    if (typeof value === "string") scope[key] = value;
  }
  return (
    <>
      <PageTitle title="Log overview">
        Sample data through 27 Nov 2026 at 10:00 UTC.
      </PageTitle>
      <DashboardPreview
        scope={scope}
        detail={typeof query.pattern === "string" ? query.pattern : undefined}
      />
    </>
  );
}
