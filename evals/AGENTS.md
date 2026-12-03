# Evaluation cases

cases.json is a catalog of specifications. Each case supplies an ID, owner, setup, input and expected observations. Preserve IDs when converting cases into executable checks. Add an edge or failure fixture before changing its owner’s behavior.

Keep cross-layer fixtures small, deterministic, and synthetic or sanitized. Pin the clock, model and scoring-set versions for replay tests. Isolate temporary databases and captured messages between scenarios. For the full archive, record fixture provenance, import order, totals and calls. Report separately what ran with doubles, with the actual archive, and with a live configured service.
