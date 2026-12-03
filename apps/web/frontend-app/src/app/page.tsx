import Dashboard from "@/components/dashboard/Dashboard";
import { defaultReportRange } from "@/services/logs.service";
import { reportForm } from "@/components/dashboard/report";
import { PageTitle } from "@/components/ui";

export default async function Home({ searchParams }: PageProps<"/">) {
  const query = await searchParams;
  const defaults = reportForm(defaultReportRange());
  const scope = { ...defaults };
  for (const key of Object.keys(scope) as (keyof typeof scope)[]) {
    const value = query[key];
    if (typeof value === "string") scope[key] = value;
  }
  return (
    <>
      <PageTitle title="Log overview">
        Filter and investigate Kubernetes log patterns.
      </PageTitle>
      <Dashboard
        key={JSON.stringify(query)}
        defaults={defaults}
        initialFilters={scope}
        initialDetail={
          typeof query.pattern === "string" ? query.pattern : undefined
        }
      />
    </>
  );
}
