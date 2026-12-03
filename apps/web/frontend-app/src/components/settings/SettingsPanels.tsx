"use client";

import { getAccount } from "@/services/account.service";
import {
  getSettings,
  testChatEndpoint,
  updateChatEndpoint,
  updateChatPrompt,
  updateEmailSettings,
  updateRetention,
  updateScoringQuestions,
} from "@/services/settings.service";
import { ReadState, useRead } from "../ReadState";
import { field, Label, pair, Panel, small, stack } from "../ui";
import AccountForm from "./AccountForm";
import SettingsForm from "./SettingsForm";

function value(data: FormData, field: string) {
  return String(data.get(field) ?? "");
}
function days(data: FormData, field: string) {
  const raw = value(data, field);
  return raw === "" ? null : Number(raw);
}

export default function SettingsPanels() {
  const accountRead = useRead("account", getAccount);
  const settingsRead = useRead("settings", getSettings);
  const account = accountRead.data;
  const settings = settingsRead.data;

  return (
    <div className="grid items-start gap-[15px] min-[851px]:grid-cols-2 [&_input]:w-full [&_label]:font-semibold [&_textarea]:w-full">
      <div className={stack}>
        {account ? (
          <Panel title="My account">
            <AccountForm initial={account} />
          </Panel>
        ) : (
          <ReadState label="account settings" {...accountRead} />
        )}
        {settings ? (
          <>
            <Panel title="S3 log storage">
              <dl
                className={
                  stack + " [&_dd]:mt-0.5 [&_dd]:font-mono [&_dd]:wrap-anywhere"
                }
              >
                <div>
                  <dt>S3 bucket</dt>
                  <dd>{settings.storage.bucket}</dd>
                </div>
                <div>
                  <dt>Raw logs prefix</dt>
                  <dd>{settings.storage.rawPrefix}</dd>
                </div>
                <div>
                  <dt>Processed logs prefix</dt>
                  <dd>{settings.storage.processedPrefix}</dd>
                </div>
              </dl>
              <small className={small}>
                Bucket and prefixes managed through Terraform.
              </small>
            </Panel>
            <Panel title="Log retention">
              <SettingsForm
                save="Save retention settings"
                onSave={async (data) => {
                  return updateRetention({
                    rawDays: days(data, "rawDays"),
                    parquetDays: days(data, "parquetDays"),
                    sqliteDays: days(data, "sqliteDays"),
                  });
                }}
              >
                <small className={small}>
                  Leave a field blank to keep that data indefinitely. Shorter
                  retention can expire existing data in the deployed app.
                </small>
                <Label title="Raw logs in S3 (days)">
                  <input
                    name="rawDays"
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    defaultValue={settings.retention.rawDays ?? ""}
                  />
                </Label>
                <Label title="LogAn Parquet in S3 (days)">
                  <input
                    name="parquetDays"
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    defaultValue={settings.retention.parquetDays ?? ""}
                  />
                </Label>
                <Label title="Dashboard log records in SQLite (days)">
                  <input
                    name="sqliteDays"
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    defaultValue={settings.retention.sqliteDays ?? ""}
                  />
                </Label>
              </SettingsForm>
            </Panel>
            <Panel title="Amazon SES email alerts">
              <SettingsForm
                save="Save email settings"
                onSave={async (data) => {
                  return updateEmailSettings({
                    region: value(data, "region"),
                    sender: value(data, "sender"),
                  });
                }}
              >
                <div className={pair}>
                  <Label title="SES region">
                    <input
                      name="region"
                      className={field}
                      defaultValue={settings.email.region ?? ""}
                      required
                    />
                  </Label>
                  <Label title="From email">
                    <input
                      name="sender"
                      className={field}
                      type="email"
                      defaultValue={settings.email.sender ?? ""}
                      required
                    />
                    <small className={small}>
                      Use an address covered by a verified SES identity in this
                      region.
                    </small>
                  </Label>
                </div>
                <small className={small}>
                  The deployed backend uses its AWS IAM role to send through the
                  SES API. Manage recipients under Alerts &amp; Issues.
                </small>
              </SettingsForm>
            </Panel>
          </>
        ) : (
          <ReadState label="workspace settings" {...settingsRead} />
        )}
      </div>
      {settings && (
        <div className={stack}>
          <Panel title="Chat LLM">
            <SettingsForm
              save="Save chat model settings"
              onSave={async (data) => {
                return updateChatEndpoint({ baseUrl: value(data, "baseUrl") });
              }}
              onTest={async (data) => {
                const result = await testChatEndpoint({
                  baseUrl: value(data, "baseUrl"),
                });
                if (result.status === "unreachable")
                  throw new Error(result.message);
                return result.simulated
                  ? "Chat endpoint passed the simulated test."
                  : "Chat endpoint is reachable.";
              }}
            >
              <Label title="OpenAI-compatible base URL">
                <input
                  name="baseUrl"
                  id="llm-base-url"
                  className={field + " font-mono"}
                  type="url"
                  pattern="https?://.+"
                  spellCheck={false}
                  defaultValue={settings.chatEndpoint?.baseUrl ?? ""}
                  required
                />
              </Label>
              <small className={small}>
                The API base URL configured for investigation chat.
              </small>
            </SettingsForm>
          </Panel>
          <Panel title="Default chat prompt">
            <SettingsForm
              save="Save default instructions"
              onSave={async (data) => {
                return updateChatPrompt({
                  instructions: value(data, "instructions"),
                });
              }}
            >
              <Label title="Instructions for future chats">
                <textarea
                  name="instructions"
                  className={field}
                  rows={5}
                  defaultValue={settings.chatPrompt?.instructions ?? ""}
                />
                <small className={small}>
                  Saved instructions are attached when a new investigation chat
                  starts.
                </small>
              </Label>
            </SettingsForm>
          </Panel>
          <Panel title="Log-scoring questions">
            <SettingsForm
              save="Save scoring questions"
              onSave={async (data) => {
                const result = await updateScoringQuestions({
                  questions: value(data, "questions").split("\n"),
                });
                return { questions: result.questions.join("\n") };
              }}
            >
              <Label title="Questions used to assess criticality">
                <textarea
                  name="questions"
                  className={field}
                  rows={7}
                  required
                  defaultValue={
                    settings.scoringQuestions?.questions.join("\n") ?? ""
                  }
                />
                <small className={small}>
                  Edit one question per line based on the team&apos;s SRE
                  experience.
                </small>
              </Label>
            </SettingsForm>
          </Panel>
        </div>
      )}
    </div>
  );
}
