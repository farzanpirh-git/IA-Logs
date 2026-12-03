import type { ChatPrompt, SettingsResponse } from "../types/settings.dto";

export const chatPromptMock: ChatPrompt = {
  id: "prompt-1",
  version: 1,
  instructions:
    "Link to relevant logs, state what is uncertain, and suggest the first three checks.",
};

export const settingsMock: SettingsResponse = {
  storage: {
    bucket: "ia-logs-archive-111122223333-us-east-1",
    rawPrefix: "raw/logsynth/cluster=eks-log-test/",
    processedPrefix: "processed/logan/cluster=eks-log-test/",
  },
  retention: { rawDays: null, parquetDays: null, sqliteDays: null },
  email: { region: "us-east-1", sender: "alerts@example.test" },
  chatEndpoint: {
    baseUrl: "http://host.docker.internal:8080/v1",
  },
  chatPrompt: chatPromptMock,
  scoringQuestions: {
    id: "questions-1",
    version: 1,
    questions: [
      "Is customer traffic affected?",
      "How many replicas or services are affected?",
      "Has automatic recovery failed?",
      "Is immediate action required?",
    ],
  },
};
