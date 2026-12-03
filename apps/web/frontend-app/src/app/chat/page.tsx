import { reportForm } from "@/components/dashboard/report";
import { defaultReportRange } from "@/services/logs.service";
import InvestigationChat from "@/components/chat/InvestigationChat";
import { PageTitle } from "@/components/ui";

export default async function ChatPage({ searchParams }: PageProps<"/chat">) {
  const query = Object.fromEntries(
    Object.entries(await searchParams).filter(
      (pair): pair is [string, string] => typeof pair[1] === "string",
    ),
  );
  return (
    <>
      <PageTitle title="Investigation chat">
        Ask about a log pattern, an incident, or the current dashboard scope.
      </PageTitle>
      <InvestigationChat
        key={new URLSearchParams(query).toString()}
        query={query}
        defaults={reportForm(defaultReportRange())}
      />
    </>
  );
}
