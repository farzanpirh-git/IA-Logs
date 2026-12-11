# Operator guide

Use IA-Logs to decide which repeating log patterns deserve investigation. Start with a time range and Kubernetes scope, verify the source and original line, then follow the incident or ask a scoped investigation question.

## Follow the Apache demo incident

### Start at the overview

Select a UTC period that includes the fresh demo. Find the Apache P1 in **Ranked log patterns**. Kubernetes filters narrow the view by cluster, namespace, node, pod and container. The report includes the start of a custom UTC range and excludes its end. [See the demo overview](screenshots/overview.png).

### Open the pattern and an event

Check the template, then expand a source event to see its timestamp, cluster, namespace, node, pod and container alongside the original line. The template groups recurring messages and the event shows what one container actually logged. The demo's impact measurements are synthetic.

![P1 Apache log pattern details with an expanded event showing its Kubernetes source fields and original log line](screenshots/pattern-details.png)

*The expanded event connects the normalized synthetic Apache proxy pattern to the recorded pod and container.*

### Find the issue and captured digest

Open **Alerts & Issues** and find the issue for the same pattern and scope. Check the alert rule and digest status before logging a resolution. Local captures appear as **Sent** after the dispatcher writes the capture file.

![Alerts and Issues lists the Apache P1 capture with Sent status and shows the matching open issue](screenshots/alerts.png)

*One captured digest and one open incident share the same Apache template. The recipient uses the reserved example.test domain.*

![Branded IA-Logs incident email with P1 priority, six matching events in a five-minute window, Kubernetes source, a normalized template and incident links](screenshots/incident-email.png)

*This sanitized packaging capture shows the same Apache fixture in a separate run, with its own UTC alert window. **Open incident in IA-Logs** returns to scoped details when the dashboard URL is configured.*

### Ask for first checks

From the pattern, choose **Investigate in Chat**. With an approved chat model configured, ask for the first checks supported by the selected logs. Follow **Inspect evidence** and compare the suggested resources with the recorded source before running any commands.

![Scoped Apache investigation with suggested Kubernetes pod and container checks, synthetic provenance and an evidence link](screenshots/scoped-chat.png)

*The reply points to the recorded pod and container, links back to the source event and leaves root cause and impact open.*

## Read the final priority

| Priority | What to inspect |
| --- | --- |
| P1 | Trusted critical evidence in scope. The demo uses synthetic impact telemetry to exercise this path. |
| P2 | A source-checked high-severity symptom or repeated failures in the policy window. |
| P3 | An isolated explicit failure. |
| P4 | Routine or recovered activity, or a fallback when the evidence or source is insufficient for a higher priority. |

Final priority is a triage result. P4 alone cannot establish that a service is healthy. Log level, an HTTP error, or a corruption message alone cannot establish business impact. The packaged demo supplies its own trusted synthetic measurements. The candidate evaluation covers specific fixtures and says little about accuracy, throughput or incident coverage on production workloads.

## Alerts and chat

- **Alerts & Issues** shows open and resolved incidents, rules, recipients and digest history. The default rule applies to P1. An **Always eligible** override can qualify a different priority, and **Muted** suppresses qualification. Thresholds use event time. Preview evaluates the rule without queuing mail.
- An open incident suppresses another notification for the same pattern, cluster and namespace. Local delivery captures the branded HTML and plain-text alternatives for inspection.
- An investigation saves its initial scope and instruction. Chat can use up to two selected patterns and one representative event per pattern, plus bounded history. Its evidence consists of recorded log text and metadata supplied by the API. In the release profile, the supplied priority follows the final policy. The model can make incorrect inferences or suggest the wrong resource. Verify the source, exact command and context before acting.
- **Settings → Chat LLM** lets an administrator save and test the deployment-approved endpoint. The test uses a synthetic prompt. The deployment supplies model ID and any credential. Edits to the default chat instruction apply to new investigations. Generation details expose the provider's finish reason when available, and the UI flags length-limited replies.

See the [local guide](local.md) for setup, configuration and troubleshooting.
