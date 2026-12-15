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

Use an isolated local project and a synthetic fixture. In your pull request, describe the operator-visible change, identify the affected layers, and report the case IDs, commands, observed results and any unavailable services. Attach screenshots for UI changes after checking that they contain only synthetic or sanitized data.

For ordinary bug reports, include the revision, runtime profile, minimal steps and expected and observed results. Use the [private reporting guidance](SECURITY.md) for suspected vulnerabilities.
