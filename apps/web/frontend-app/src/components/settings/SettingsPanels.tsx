"use client";

import { getAccount } from "@/services/account.service";
import { getSettings } from "@/services/settings.service";
import { ReadState, useRead } from "../ReadState";
import { field, Label, pair, Panel, small, stack } from "../ui";
import PreviewForm from "./PreviewForm";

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
            <PreviewForm save="Save account settings">
              <div className={pair}>
                <Label title="Username">
                  <input
                    className={field}
                    name="username"
                    defaultValue={account.username}
                    required
                  />
                </Label>
                <Label title="Email address">
                  <input
                    className={field}
                    name="email"
                    type="email"
                    defaultValue={account.email ?? ""}
                    required
                  />
                </Label>
              </div>
              <Label title="New password">
                <input
                  className={field}
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  placeholder="Optional"
                />
                <small className={small}>
                  Leave blank to keep your current password.
                </small>
              </Label>
            </PreviewForm>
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
              <PreviewForm save="Save retention settings">
                <small className={small}>
                  Leave a field blank to keep that data indefinitely. Shorter
                  retention can expire existing data in the deployed app.
                </small>
                <Label title="Raw logs in S3 (days)">
                  <input
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    defaultValue={settings.retention.rawDays ?? ""}
                  />
                </Label>
                <Label title="LogAn Parquet in S3 (days)">
                  <input
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    defaultValue={settings.retention.parquetDays ?? ""}
                  />
                </Label>
                <Label title="Dashboard log records in SQLite (days)">
                  <input
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    defaultValue={settings.retention.sqliteDays ?? ""}
                  />
                </Label>
              </PreviewForm>
            </Panel>
            <Panel title="Amazon SES email alerts">
              <PreviewForm save="Save email settings">
                <div className={pair}>
                  <Label title="SES region">
                    <input
                      className={field}
                      defaultValue={settings.email.region ?? ""}
                      required
                    />
                  </Label>
                  <Label title="From email">
                    <input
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
              </PreviewForm>
            </Panel>
          </>
        ) : (
          <ReadState label="workspace settings" {...settingsRead} />
        )}
      </div>
      {settings && (
        <div className={stack}>
          <Panel title="Chat LLM">
            <PreviewForm save="Save chat model settings" connectionTest>
              <Label title="OpenAI-compatible base URL">
                <input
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
            </PreviewForm>
          </Panel>
          <Panel title="Default chat prompt">
            <PreviewForm save="Save default instructions">
              <Label title="Instructions for future chats">
                <textarea
                  className={field}
                  rows={5}
                  defaultValue={settings.chatPrompt?.instructions ?? ""}
                />
                <small className={small}>
                  Saved instructions are attached when a new investigation chat
                  starts.
                </small>
              </Label>
            </PreviewForm>
          </Panel>
          <Panel title="Log-scoring questions">
            <PreviewForm save="Save scoring questions">
              <Label title="Questions used to assess criticality">
                <textarea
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
            </PreviewForm>
          </Panel>
        </div>
      )}
    </div>
  );
}
