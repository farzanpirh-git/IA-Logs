# Shared Python backend

FastAPI and the worker ship in the same image with separate process entry points. Both use the same domain, application ports, schema and SQLite adapter. Start with one migration step before either process accepts work.

Wire concrete adapters at process startup. Have application ports expose only the operations the use case requires. Keep API and worker entry points independent of each other. Changes to a shared model must cover both processes in specs/layers.md and evals/cases.json.
