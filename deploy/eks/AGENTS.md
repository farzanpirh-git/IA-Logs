# EKS profile

Reuse existing infrastructure and manifests when available. Route UI and /api/v1 on one origin, deploy the frontend independently, mount SQLite only in the single backend pod, and reach the LLM through its approved internal Service.

Specify secret references, workload role, lifecycle ownership and migration ordering before editing manifests. Validate EKS-01 on rendered configuration and STORAGE-01 against representative existing rules. Keep cloud verification distinct from local capture.
