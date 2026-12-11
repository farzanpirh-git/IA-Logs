# IA-Logs

When Kubernetes logs repeat the same message across pods, it takes time to find the pattern worth investigating. IA-Logs groups repetitive messages into templates, preserves original events and Kubernetes source fields, and assigns one final P1–P4 priority to each pattern in the release demo.

Open the ranked pattern from the overview, expand an event to check its source and timestamp, then find the corresponding issue in **Alerts & Issues** or open an evidence-scoped investigation. Priority helps order the work. A P4 can mean insufficient evidence, and neither a log line nor an assistant reply establishes impact on its own.

![IA-Logs dashboard with 12 synthetic events, one critical Apache pattern and the ranked P1 and P4 pattern rows](docs/screenshots/overview.png)

*Log overview for the synthetic demo. Kubernetes filters and the UTC range carry through to pattern details.*

## How it fits together

```mermaid
flowchart LR
    logs["Synthetic or Kubernetes logs"] --> archive["LogAn templates and events"]
    archive --> worker["Worker: import, priority, alerts"]
    worker --> db["SQLite"]
    db --> app["FastAPI and Next.js"]
    app --> chat["Scoped chat"]
    db --> mail["Incident digest"]
```

## Try the local demo

From the repository root on a Mac with Docker Desktop running:

```sh
export COMPOSE_PROJECT_NAME="ia-logs-demo-$(date -u +%Y%m%d%H%M%S)"
export WEB_PORT=3100
dc() { docker compose -f deploy/compose/release.yaml "$@"; }

dc up -d --build --wait web
dc run --rm setup show-token
dc run --rm setup set-password
bash scripts/run_release_demo.sh
```

In a private terminal, copy the single-use token from the first setup command and enter it when the second command prompts you. Choose an admin password of 8–1,024 characters. If port 3100 is in use, set `WEB_PORT` to a free port and open that address. The demo generates fresh synthetic logs. Sign in as `admin` and look for the Apache P1 in the dashboard. [Open the local dashboard](http://127.0.0.1:3100/)

## Documentation

- [Local Compose guide](docs/local.md) for requirements, setup, configuration, backups and teardown
- [Operator guide](docs/operator-guide.md) for the path from a ranked pattern to an incident and scoped chat
- [Architecture](docs/architecture.md) for local and AWS data flows
- [AWS and EKS deployment preview](docs/eks-preview.md) for requirements, configuration and validation
- [v0.1.0 pre-release notes](docs/v0.1.0.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Upstream credits](docs/upstream.md)

## License

IA-Logs source code owned by the project is licensed under the [Apache License 2.0](LICENSE). Third-party code, tools, models, and assets retain their own terms. See the [third-party notices](THIRD_PARTY_NOTICES.md) for attribution and asset rights.
