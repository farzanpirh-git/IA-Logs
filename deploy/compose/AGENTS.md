# Local Compose profile

Run Next.js, FastAPI and the worker as separate services. Share the backend image and SQLite volume, mount the archive read-only, and publish the web app on loopback. The worker captures digests locally. The local test profile can select deterministic scoring and a chat stub.

Specify required configuration, defaults, mounts and bootstrap order first. Exercise LOCAL-01 against a fresh volume and again after restart. Use ACCEPT-01 for sample import. Record the real Mac-hosted chat connection check separately from stub results.
