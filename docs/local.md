# Run IA-Logs locally

Use a fresh Docker Compose project to try the release demo with synthetic logs. It runs the Next.js dashboard on loopback, with FastAPI and SQLite behind it. The demo captures alert email in its own SQLite volume and capture directory.

## Requirements

- Git and a running Docker Desktop installation with Docker Compose on macOS. Docker builds the app with Node.js 22 and Python 3.12 in containers. The verified local target is Apple Silicon macOS with Docker Desktop and native arm64 containers. Allow 3 GiB for the LogAn container plus resources for the other services. Other host and architecture combinations need a fresh end-to-end run.
- The first build needs network access to pull public base images, npm and PyPI dependencies, LogAn and Drain3-rs sources, PyTorch CPU wheels, pinned MiniLM2 weights and DuckDB assets. The local demo uses no AWS credentials or private images. The first import downloads the pinned Kev Q4 ONNX model from Hugging Face into a named model cache. Its revision is `5a827091b3d58fe4fdfc02a5a5b2ce364047d678`.
- Chat is optional and needs a separate approved OpenAI-compatible server. The repository's Gemma image uses llama.cpp and the pinned Gemma 3 1B Instruct Q4_K_M GGUF. It uses the model ID `gemma-3-1b-it` and a 2,048-token context by default. The [upstream credits](upstream.md) link to model terms.

## Set up and verify the demo

Run the [Compose quickstart](../README.md#try-the-local-demo) from the checkout root. Use a free loopback port and keep the same `COMPOSE_PROJECT_NAME` for subsequent commands. Run the two first-account commands in a private interactive terminal. The password prompt accepts 8–1,024 characters. Once the account exists, the setup command refuses another redemption.

After the import finishes, open the dashboard and check **Last hour** in UTC. The reference run imported six Apache P1 events and six HAProxy P4 events. It wrote one branded capture for Apache, then replayed the Apache input with no new scorer calls or emails. The HAProxy input added no email. Use a new project for a fresh demo run.

To inspect the capture and resume the same project later, use the `dc` function from the quickstart:

```sh
dc exec -T api cat /data/captured-emails/digest-1.json
dc down
dc up -d --wait web
```

## Optional chat

Run an approved OpenAI-compatible model separately. For the verified Docker Desktop setup with a llama.cpp server on host port 8081 serving Gemma 3 1B Instruct:

```sh
export CHAT_BASE_URL=http://host.docker.internal:8081/v1
export CHAT_MODEL_ID=gemma-3-1b-it
dc up -d --wait web
```

In **Settings → Chat LLM**, save the matching approved URL and use **Test connection**. That request sends a synthetic prompt. Evidence-scoped first-check replies need support for the constrained response format. For Gemma, the API uses llama.cpp’s `/props`, `/apply-template` and `/tokenize` endpoints to compute its token budget before calling `/v1/chat/completions`.

## Configuration and storage

| Setting | How it is used |
| --- | --- |
| `COMPOSE_PROJECT_NAME` | Selects the project's services and named volumes. Use a distinct value for a separate installation or fixture run. |
| `WEB_PORT` | Loopback dashboard port. The release configuration also uses it for incident links in captured email. |
| `CHAT_BASE_URL` | Deployment-approved base URL. Unset leaves chat disabled. For a Docker Desktop host server listening on port 8081, use `http://host.docker.internal:8081/v1`. Save the same URL in **Settings → Chat LLM** and use **Test connection**. |
| `CHAT_MODEL_ID`, `CHAT_API_TOKEN` | The model ID and optional credential stay with the server configuration. Use private configuration for the token. |
| `CHAT_CONTEXT_TOKENS`, `CHAT_MAX_OUTPUT_TOKENS` | Capacity of the chat server and reply budget. Match these to the server. Defaults are 2,048 and 512 tokens. |
| SQLite and captures | The project keeps `/data/ia-logs.sqlite` and `/data/captured-emails/` on its `sqlite` volume. Only the setup and init services mount the setup-token volume. |
| Demo archive and model cache | Generated files and the model cache live in separate `demo` and `models` volumes. The dashboard and API read the imported data from SQLite. |

You can edit retention settings for raw, Parquet and SQLite data. The schema defaults each to 30 days and permits a disabled value. The local release profile has no scheduled purge and makes no S3 lifecycle changes, so plan storage maintenance accordingly.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| The dashboard won't start | Confirm Docker is running, the loopback port is free, and the init service completed. Check Compose logs for `init`, `api` and `web`. |
| First sign-in fails | Complete terminal setup before signing in as `admin`. Reuse the same project name if resuming an existing install. |
| No patterns appear | Confirm the demo completed and select a UTC range covering its generated timestamps. A failed LogAn or archive run should be visible in the command output. Verify network access for the first container and model pulls. |
| Chat connection fails | Confirm the model server is reachable from the API container, and the deployed and saved base URLs match. Verify the model ID and any token privately. If input is too large, shorten instructions or narrow investigation scope. |
| No capture appears | Check the incident, default rule or override, recipient list and digest history in **Alerts & Issues**. The demo exercises a local capture rather than live delivery. |

## Backup and teardown

Use the same project and `dc` function from the quickstart. From the checkout root, set `backup_dir` to an existing protected directory using its absolute path, then run:

```sh
backup_dir=/absolute/path/to/private/backups
umask 077
dc exec -T api python -c 'import sqlite3; src = sqlite3.connect("/data/ia-logs.sqlite"); dst = sqlite3.connect("/tmp/ia-logs-backup.sqlite"); src.backup(dst); dst.close(); src.close()'
dc cp api:/tmp/ia-logs-backup.sqlite "$backup_dir/ia-logs-backup.sqlite"
sqlite3 "$backup_dir/ia-logs-backup.sqlite" 'PRAGMA integrity_check;'
```

Confirm the integrity check prints `ok` and retain the captured emails separately if you need the rendered records.

`docker compose down` for the selected release project stops the services and keeps the volumes. Reuse the project name when restarting. Add `--volumes` only when retiring the demo and after verifying any backup you need. Removing volumes deletes the database, captured email, generated archive, setup state and cached model for that project.


## Verify the final-priority API after account setup

Complete the existing one-time `setup show-token` / `setup set-password` flow first. The evaluator does not redeem tokens, create accounts, guess a default password, or rotate an account. It logs in through Next.js using an explicitly supplied private JSON credential file, and uses the same source for an already initialized test instance. A pending password rotation must be completed through the normal account flow before evaluation.

Create the credential file outside the checkout in a private terminal. Values are entered through hidden prompts; only its path is placed in the command line or environment:

```sh
private_eval_dir=$(mktemp -d)
export IA_LOGS_EVAL_CREDENTIALS_FILE="$private_eval_dir/credentials.json"
python3 - <<'PYCREDS'
import getpass, json, os
username = input("Existing username [admin]: ").strip() or "admin"
password = getpass.getpass("Existing password: ")
fd = os.open(os.environ["IA_LOGS_EVAL_CREDENTIALS_FILE"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as out:
    json.dump({"username": username, "password": password}, out)
PYCREDS
```

After running the demo, copy its generated synthetic fixture data to an ignored local directory; this supplies the expected event/source metadata, not login credentials:

```sh
mkdir -p .local-scoring-pilot/release-api
dc run --rm --no-deps -v "$PWD/.local-scoring-pilot/release-api:/eval-output" worker \
  python -c 'import shutil; shutil.copytree("/demo", "/eval-output", dirs_exist_ok=True)'
python3 evals/check_final_priority_api.py \
  --url "http://127.0.0.1:$WEB_PORT" \
  --archive .local-scoring-pilot/release-api/stages/all \
  --credentials-file "$IA_LOGS_EVAL_CREDENTIALS_FILE"
```

The evaluator checks P1–P4 filters, event/bucket counts, original logs and Kubernetes source fields, ordering, and absence of private scoring diagnostics. It writes only report/detail artifacts under `--archive`; it never writes credentials there. Keep those artifacts synthetic and outside commits. Delete the private credential file when finished.

Credential-source contract (eval-owned, no production-auth change): a current-user-owned regular JSON file, owner-only permissions (for example 0600), at most 16 KiB, with nonempty string username (up to 100 characters) and password (up to 1,024 characters). Symlinks, public permissions and malformed files fail before login, with no file contents echoed. Missing or rejected credentials do not trigger fallback or account changes. The URL must use HTTPS or loopback HTTP, have no credentials/query/fragment, and login redirects are not followed. Authentication errors are sanitized; cookies, CSRF/setup tokens and passwords never enter reports or CLI output.

Regression case `EVAL-RELEASE-SETUP`: fresh local SQLite + real existing setup CLI redemption + normal API login through an explicit private credential source; repeat login against the initialized account, reject default/token login, missing/unsafe/malformed sources and pending rotation, preserve all existing report assertions, and verify no credential output or rewriting. The public source distribution has no internal Spec.md/layer-case catalog; this guide and the focused runnable eval tests own this verification contract.


Run the focused setup/eval regressions in the release worker image (each test uses its own temporary database):

```sh
dc run --rm --no-deps worker python -m unittest -v \
  evals.test_local_setup evals.test_final_priority_api_setup
```

Verified on 2026-12-15 against public main ec88c96 plus this eval patch: all nine tests passed. A fresh release project on loopback port 3114 completed existing CLI setup, generated/imported the two-case demo, and passed the evaluator twice using the same explicit private credential source: 12 events (P1=6, P2=0, P3=0, P4=6), both source cases passed, four filters/buckets reconciled, and no internal scoring diagnostics or credential/CSRF output. The normal demo captured one local email; replay added none. No setup/auth/scoring/AWS production code was modified.
