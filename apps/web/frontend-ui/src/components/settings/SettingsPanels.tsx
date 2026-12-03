import { field, Label, pair, Panel, small, stack } from "../ui";
import PreviewForm from "./PreviewForm";

export default function SettingsPanels() {
  return (
    <div className="grid items-start gap-[15px] min-[851px]:grid-cols-2 [&_input]:w-full [&_label]:font-semibold [&_textarea]:w-full">
      <div className={stack}>
        <Panel title="My account">
          <PreviewForm save="Save account settings">
            <div className={pair}>
              <Label title="Username">
                <input
                  className={field}
                  name="username"
                  defaultValue="sre-admin"
                  required
                />
              </Label>
              <Label title="Email address">
                <input
                  className={field}
                  name="email"
                  type="email"
                  defaultValue="admin@example.test"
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
                Use a sample value here. The demo clears it on save.
              </small>
            </Label>
          </PreviewForm>
        </Panel>
        <Panel title="S3 log storage">
          <dl
            className={
              stack + " [&_dd]:mt-0.5 [&_dd]:font-mono [&_dd]:wrap-anywhere"
            }
          >
            <div>
              <dt>S3 bucket</dt>
              <dd>ia-logs-archive-111122223333-us-east-1</dd>
            </div>
            <div>
              <dt>Raw logs prefix</dt>
              <dd>raw/logsynth/cluster=eks-log-test/</dd>
            </div>
            <div>
              <dt>Processed logs prefix</dt>
              <dd>processed/logan/cluster=eks-log-test/</dd>
            </div>
          </dl>
          <small className={small}>
            Sample bucket and prefixes managed through Terraform.
          </small>
        </Panel>
        <Panel title="Log retention">
          <PreviewForm save="Save retention settings">
            <small className={small}>
              Leave a field blank to keep that data indefinitely. Shorter
              retention can expire existing data in the deployed app.
            </small>
            <Label title="Raw logs in S3 (days)">
              <input className={field} type="number" min="1" step="1" />
            </Label>
            <Label title="LogAn Parquet in S3 (days)">
              <input className={field} type="number" min="1" step="1" />
            </Label>
            <Label title="Dashboard log records in SQLite (days)">
              <input className={field} type="number" min="1" step="1" />
            </Label>
          </PreviewForm>
        </Panel>
        <Panel title="Amazon SES email alerts">
          <PreviewForm save="Save email settings">
            <div className={pair}>
              <Label title="SES region">
                <input className={field} defaultValue="us-east-1" required />
              </Label>
              <Label title="From email">
                <input
                  className={field}
                  type="email"
                  defaultValue="alerts@example.test"
                  required
                />
                <small className={small}>
                  Use an address covered by a verified SES identity in this
                  region.
                </small>
              </Label>
            </div>
            <small className={small}>
              The deployed backend uses its AWS IAM role to send through the SES
              API. Manage recipients under Alerts &amp; Issues.
            </small>
          </PreviewForm>
        </Panel>
      </div>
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
                defaultValue="http://host.docker.internal:8080/v1"
                required
              />
            </Label>
            <small className={small}>
              Enter the API base URL, such as
              http://host.docker.internal:8080/v1. The connection test is
              simulated here.
            </small>
          </PreviewForm>
        </Panel>
        <Panel title="Default chat prompt">
          <PreviewForm save="Save default instructions">
            <Label title="Instructions for future chats">
              <textarea
                className={field}
                rows={5}
                defaultValue="Link to relevant logs, state what is uncertain, and suggest the first three checks."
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
                  "Is customer traffic affected?\nHow many replicas or services are affected?\nHas automatic recovery failed?\nIs immediate action required?"
                }
              />
              <small className={small}>
                Edit one question per line based on the team&apos;s SRE
                experience. Sample priorities are fixed in this demo.
              </small>
            </Label>
          </PreviewForm>
        </Panel>
      </div>
    </div>
  );
}
