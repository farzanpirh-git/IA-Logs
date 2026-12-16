# Contributing

Start with the [project overview](README.md). For behavior or contract changes, update the relevant specification and evaluation cases in the development checkout before changing runtime code.

## Frontend checks

Run these commands with Node.js 22 from a clean checkout. Contributors and CI use the same `npm test` entry point.

```sh
cd apps/web/frontend-app
npm ci
npm test
npm run lint
npm run typecheck
npm run build
```

`npm test` compiles [the chart tests](apps/web/frontend-app/src/components/dashboard/volume-buckets.test.ts) into a temporary directory and runs them with Node's test runner. The cases cover daily buckets with partial UTC boundaries, weekly totals, and legacy Unassessed counts displayed as P4. The test command requires neither a running API nor mock-mode configuration.

## Backend and Compose checks

From the repository root, activate a Python 3.12 virtual environment and run the same checks as [CI](.github/workflows/ci.yml).

```sh
python -m pip install -r backend/requirements.txt
python -m unittest -v evals.test_local_setup evals.test_final_priority_api_setup evals.test_asset_cleanup
docker compose -f deploy/compose/release.yaml --profile "*" config --quiet
```

To exercise the release API against running services, follow the [local demo](docs/local.md#set-up-and-verify-the-demo) and [final-priority API verification](docs/local.md#verify-the-final-priority-api-after-account-setup).

## Pull requests and bug reports

Use an isolated local project and a synthetic fixture. In your pull request, describe the operator-visible change, identify the affected layers, and report the case IDs, commands, observed results and any unavailable services. Attach screenshots for UI changes after checking that they contain only synthetic or sanitized data.

For ordinary bug reports, include the revision, runtime profile, minimal steps and expected and observed results. Use the [private reporting guidance](SECURITY.md) for suspected vulnerabilities.
