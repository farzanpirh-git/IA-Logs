import SettingsPanels from "@/components/settings/SettingsPanels";
import { PageTitle } from "@/components/ui";

export default function SettingsPage() {
  return (
    <>
      <PageTitle title="Settings">
        Manage your account, log retention, email sender, and investigation
        preferences.
      </PageTitle>
      <SettingsPanels />
    </>
  );
}
