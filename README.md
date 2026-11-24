# IA Logs — Kubernetes Log Generation & S3 Collection Lab

> A disposable, Terraform-managed AWS EKS laboratory for generating structured application logs with Expanso, running multiple Kubernetes Jobs through Helm, collecting container logs with Fluent Bit, and storing enriched JSONL events in Amazon S3.

**Status:** Learning / proof of concept · **Deployment:** AWS `us-east-1` · **Compute:** one EKS managed EC2 worker (`t3.small`) · **Not production-ready**

[Quick start](#quick-start) · [Architecture](#architecture) · [Tools and benefits](#tools-and-benefits) · [Testing](#testing-the-pipeline) · [Cleanup](#complete-cleanup) · [Important notes](#important-notes)

## What is this project about?

IA Logs is a practical DevOps/SRE portfolio project for exploring the first stage of an observability pipeline: **generate → collect → enrich → store → inspect**. It demonstrates how separately scheduled Kubernetes workloads can write logs to stdout, how a node-level collector can attach real Kubernetes identities, and how events can be archived centrally in S3.

The immediate project goals are to:

- Generate bounded batches of mock JSON application logs from multiple Kubernetes Jobs.
- Record which **service label, pod, container, namespace, and Kubernetes node** produced each event.
- Filter the generator's plain-text summary line so stored output is JSONL.
- Persist Fluent Bit read offsets and upload buffers **on the same EC2 node** to tolerate collector restarts.
- Provision and tear down the test infrastructure reproducibly, without paying for an idle EKS cluster overnight.

**Scope limitation:** The current chart creates three *distinct labeled pods*, but all three invoke **`logsim-app`** with `error-storm`. They do **not** implement actual payment, authentication, or order-service behavior; nor do they simulate three node locations. The project also does not yet implement deduplication, AI analysis, alerting, or real MySQL/RabbitMQ/Elasticsearch log generation.

## Architecture

```text
Mac developer workstation
  ├─ Terraform ──> VPC (public subnets, no NAT), EKS + one t3.small node
  │                ECR, private S3 bucket, Fluent Bit IAM role (IRSA)
  ├─ Docker ─────> Expanso image ──> ECR
  └─ Helm ───────> Kubernetes Jobs + Fluent Bit DaemonSet

EKS: log-generators namespace / single managed EC2 node
  incident-payment         ┐
  incident-authentication  ├─ container stdout (JSON events + summary)
  incident-orders          ┘                 │
                                             ▼
                    Fluent Bit DaemonSet (one per node)
                    Tail → JSON-line filter → Kubernetes enrichment
                    Tail offset DB + S3 buffer stored on node
                                             │
                                             ▼
                          Amazon S3: expanso/YYYY/MM/DD/...jsonl
                                             │
                                             ▼
                          AWS CLI download → jq validation
```

The chart labels each Job with `lab.ia-logs/source`, `lab.ia-logs/service`, and `lab.ia-logs/source-type`. Fluent Bit's Kubernetes filter can attach pod and node identity (`kubernetes.host`, `pod_name`, `container_name`, `namespace_name`) alongside these labels. **Node host metadata is actual placement, not a fabricated field.**

## Tools and benefits

| Tool | How IA Logs uses it | Why this choice |
|---|---|---|
| **Terraform** | Provisions VPC, EKS managed node, ECR, S3, IRSA role/policy | Versioned infrastructure, repeatable `apply`/`destroy`, readable `.tf` files |
| **Amazon EKS + EC2 managed node group** | Executes one small worker running Jobs and a Fluent Bit DaemonSet | Genuine Kubernetes API, scheduling, pod and node logs; supports DaemonSets unlike EKS Fargate |
| **Docker** | Builds `python:3.12-slim` container with Expanso CLIs | Same application image across test runs; runtime arguments can change in Helm |
| **Amazon ECR** | Stores `ia-logs/logsim:v1` | Private, AWS-integrated image distribution to EKS |
| **Helm** | Templates three simulator Jobs; configures official Fluent Bit chart | Parameterized workloads, reproducible Kubernetes releases |
| **Expanso Log Simulators** | Runs `logsim-app` with different rates, counts, seeds | Controlled synthetic application traffic and `error-storm` scenario |
| **Fluent Bit** | Tails container files as a DaemonSet, filters, parses/enriches, batches to S3 | Low-footprint agent, offset tracking, multi-pod aggregation, buffered upload |
| **Amazon S3** | Holds JSONL objects under `expanso/` | Durable object storage, low-cost batch inspection; lifecycle expiry |
| **AWS IAM / IRSA** | Gives only `logging/fluent-bit` access to the log bucket | Avoids static AWS keys in pods; prefix-restricted S3 access |
| **AWS CLI, kubectl, jq** | Troubleshooting, validation and downloads | Transparent, scriptable end-to-end checks |

## Repository layout

```text
ia-logs/
├── terraform/
│   ├── main.tf              # Provider and VPC module
│   ├── eks.tf               # EKS cluster and node group
│   ├── ecr.tf               # ECR repo: ia-logs/logsim
│   ├── s3.tf                # Private bucket, encryption, lifecycle
│   ├── fluentbit-iam.tf     # IRSA trust and S3 permissions
│   ├── variables.tf
│   └── outputs.tf
├── simulator/Dockerfile
├── scripts/push-image.sh
├── helm/
│   ├── log-simulator/
│   │   ├── Chart.yaml
│   │   ├── values.yaml
│   │   └── templates/job.yaml
│   └── fluent-bit/values.yaml
└── .gitignore
```

Multiple `.tf` files in `terraform/` are loaded together as **one Terraform root module**. You only need `terraform init/plan/apply` once per configuration change.

## Before you begin

- An AWS account and IAM credentials authorized to create **EKS, EC2/VPC, IAM/OIDC, S3, ECR and supporting resources**. Use a dedicated test identity; don't put keys in code.
- `terraform`, `aws`, `docker`, `helm`, `kubectl`, `jq`, `git`, and `curl` installed.
- A usable AWS CLI profile and a Docker daemon running locally.
- Access to a network where your current public IPv4 address can reach the EKS API.
- Funds or eligible AWS credits. **EKS control-plane charges apply even when Jobs have finished.** This is not a zero-cost experiment.

> **Review these repository-specific items before deploying:**
>
> 1. `terraform/eks.tf` currently specifies Kubernetes **1.37**. Verify this version is offered in your chosen region under **standard support**; otherwise choose a supported standard-support version. Extended support costs substantially more.
> 2. `terraform/fluentbit-iam.tf` in the uploaded snapshot contains an **IAM action/resource mismatch** (see [IAM policy fix](#fix-the-fluent-bit-s3-iam-policy)). Apply the correction before deployment.
> 3. The S3 bucket name and Fluent Bit region are fixed to `us-east-1`. If changing region, update `terraform/s3.tf` and `helm/fluent-bit/values.yaml`, not just the Terraform variable.
> 4. The node is `t3.small` with a 20-GiB disk. Capacity is intentionally limited; monitor pod scheduling and memory pressure.

## Quick start

Run commands from the repository root unless a step says otherwise.

### 1 — Select your AWS identity

```bash
aws configure list-profiles
export AWS_PROFILE=YOUR_PROFILE
export AWS_REGION=us-east-1
aws sts get-caller-identity
```

Confirm you are in the intended AWS account. AWS environment credentials can override a configured profile; review `aws configure list` when permissions differ between sessions.

### 2 — Fix the Fluent Bit S3 IAM policy

In `terraform/fluentbit-iam.tf`, **bucket-level** actions must use the bucket ARN and **object-level** actions must use `.../expanso/*`. The snapshot's second policy statement incorrectly mixes both. Preserve the trust policy and role definitions; replace just the `data "aws_iam_policy_document" "fluentbit_s3"` block with:

```hcl
data "aws_iam_policy_document" "fluentbit_s3" {
  statement {
    sid    = "BucketMetadata"
    effect = "Allow"
    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket",
      "s3:ListBucketMultipartUploads"
    ]
    resources = [aws_s3_bucket.logs.arn]
  }

  statement {
    sid    = "WriteLogObjects"
    effect = "Allow"
    actions = [
      "s3:PutObject",
      "s3:AbortMultipartUpload",
      "s3:ListMultipartUploadParts"
    ]
    resources = ["${aws_s3_bucket.logs.arn}/expanso/*"]
  }
}
```

This avoids granting unrestricted S3 access and ensures action/resource combinations match AWS IAM semantics. **The documentation does not silently modify your Terraform source.**

### 3 — Provision AWS infrastructure

```bash
MY_IP=$(curl -4 -fsS https://checkip.amazonaws.com | tr -d '\n')
terraform -chdir=terraform init
terraform -chdir=terraform fmt -check
terraform -chdir=terraform validate
terraform -chdir=terraform plan -var="admin_cidr=${MY_IP}/32"
terraform -chdir=terraform apply -var="admin_cidr=${MY_IP}/32"
```

Inspect the plan before approval. The configuration creates a VPC with two public subnets and **no NAT gateway**, EKS (`eks-log-test`), one managed `t3.small` worker, an ECR repository (`ia-logs/logsim`), a private S3 bucket and an IRSA role. The EKS API public endpoint is restricted to `admin_cidr`.

Check the outputs:

```bash
terraform -chdir=terraform output
aws eks update-kubeconfig --region "$AWS_REGION" --name eks-log-test
kubectl get nodes -o wide
```

### 4 — Build the simulator image and push it

```bash
docker build --platform linux/amd64 -t expanso-logsim:v1 ./simulator
# Optional local smoke test
docker run --rm --platform linux/amd64 expanso-logsim:v1 \
  --rate 10 --count 5 --scenario error-storm --output -

chmod +x scripts/push-image.sh
./scripts/push-image.sh
```

The script defaults to local image `expanso-logsim:v1`, tag `v1`, repository `ia-logs/logsim`, and region `us-east-1`. It uses your currently selected AWS credentials. The image is built once; log rate/count/seed changes belong in Helm values, not a Docker rebuild.

### 5 — Install Fluent Bit before generating logs

```bash
helm repo add fluent https://fluent.github.io/helm-charts
helm repo update

export LOG_BUCKET=$(terraform -chdir=terraform output -raw logs_bucket_name)
export FLUENTBIT_ROLE=$(terraform -chdir=terraform output -raw fluentbit_role_arn)

sed -e "s|REPLACE_BUCKET|${LOG_BUCKET}|g" \
    -e "s|REPLACE_ROLE_ARN|${FLUENTBIT_ROLE}|g" \
    helm/fluent-bit/values.yaml > /tmp/ia-fluent-bit-values.yaml

helm upgrade --install fluent-bit fluent/fluent-bit \
  --namespace logging --create-namespace \
  -f /tmp/ia-fluent-bit-values.yaml --wait --timeout 5m

kubectl get daemonsets,pods -n logging
kubectl logs -n logging daemonset/fluent-bit --tail=60
```

The values file mounts `/var/log` read-only and `/var/lib/ia-fluent-bit` as on-node collector state. It tails only `*_log-generators_*.log`, ignores non-JSON-object lines, merges JSON under `event`, adds Kubernetes labels, and uploads JSONL files to `s3://BUCKET/expanso/`. Current S3 settings: **`Total_File_Size 1M`** and **`Upload_Timeout 1m`**. Fluent Bit's S3 plugin rejects sizes smaller than 1 MB; one minute is an approximate batch deadline, not a clock-precise schedule.

### 6 — Run the three Jobs via Helm

```bash
export ECR_URL=$(terraform -chdir=terraform output -raw logsim_ecr_url)
helm lint ./helm/log-simulator --set image.repository="$ECR_URL"
helm template incident ./helm/log-simulator \
  --set image.repository="$ECR_URL" > /tmp/ia-logsim-rendered.yaml

helm install incident ./helm/log-simulator \
  --namespace log-generators --create-namespace \
  --set image.repository="$ECR_URL"

kubectl get jobs,pods -n log-generators -o wide
```

Current simulator settings in `helm/log-simulator/values.yaml`:

| Job | Label `lab.ia-logs/service` | CLI | Rate | Count | Seed |
|---|---|---|---:|---:|---:|
| `incident-payment` | `payment-service` | `logsim-app --scenario error-storm` | 20/s | 2,000 | 101 |
| `incident-authentication` | `authentication-service` | `logsim-app --scenario error-storm` | 15/s | 1,500 | 202 |
| `incident-orders` | `order-service` | `logsim-app --scenario error-storm` | 10/s | 1,000 | 303 |

**Total target: 4,500 log events.** The names are *labels*, not distinct business-domain log generators. All pods can run on the same EC2 node. Do not expect real multi-node aggregation without adding a second node.

## Testing the pipeline

### Confirm Jobs finished

```bash
kubectl wait -n log-generators --for=condition=complete job/incident-payment --timeout=5m
kubectl wait -n log-generators --for=condition=complete job/incident-authentication --timeout=5m
kubectl wait -n log-generators --for=condition=complete job/incident-orders --timeout=5m
kubectl get pods -n log-generators -o wide
```

Inspect the source stdout and the collector:

```bash
kubectl logs -n log-generators job/incident-payment --tail=10
kubectl logs -n logging daemonset/fluent-bit --since=15m
```

The generator may emit an operational summary such as `[logsim] events=...`; Fluent Bit's grep filter is designed to exclude it from S3. Filtering by a line starting with `{` is **not full JSON validation**.

### Check S3 and validate JSONL

```bash
aws s3 ls "s3://${LOG_BUCKET}/expanso/" --recursive
mkdir -p logs/s3-test
aws s3 sync "s3://${LOG_BUCKET}/expanso/" logs/s3-test/

# Count parseable JSON-object records (assuming only new test data in the bucket)
find logs/s3-test -type f -name '*.jsonl' -exec cat {} + | \
  jq -Rrc 'fromjson? | select(type == "object")' | wc -l

# Check source / pod / node attribution
find logs/s3-test -type f -name '*.jsonl' -exec cat {} + | \
  jq -Rrc 'fromjson? | select(type == "object")' | \
  jq -r '[.kubernetes.labels["lab.ia-logs/service"] // "unknown", \
          .kubernetes.pod_name // "unknown", \
          .kubernetes.host // "unknown"] | @tsv' | sort | uniq -c
```

Uploads are asynchronous. Wait for the collector to flush before comparing event counts; rerunning experiments into the same prefix can mix datasets. A generated-count match is a target, **not an exactly-once guarantee**.

### Troubleshooting quick reference

| Symptom | Check |
|---|---|
| Helm `values.yaml` parse error | `values.yaml` must contain **only YAML values**; `{{ ... }}` belongs under `templates/`; use spaces, not tabs |
| Fluent Bit CrashLoopBackOff: `total_file_size must be at least 1MB` | Use `Total_File_Size 1M` or greater and redeploy Helm values |
| No S3 objects | Inspect Fluent Bit pod logs; check IRSA role annotation/trust, S3 IAM actions, bucket output, and buffering window |
| EKS `AccessDenied` | Confirm `AWS_PROFILE` and `aws sts get-caller-identity`; Terraform needs EKS, EC2, IAM, ECR, S3 and sometimes SSM permissions |
| Jobs pending | Check `kubectl describe pod` and node CPU/memory; `t3.small` has limited capacity |
| Partial deployment after failed apply | Inspect `terraform state list` and `terraform plan`; don't delete state files or manually recreate tracked resources |
| Empty or mixed JSONL | Check filtering/parsing; inspect a real S3 object and collect only the intended test release |

## Complete cleanup

This lab is designed to be **destroyed at the end of each session**. EKS and EC2 continue costing money while idle. Terraform `force_delete` on ECR and `force_destroy` on S3 mean the image repository and log objects can be deleted during `terraform destroy`.

1. **Download anything important** from S3 before deleting it. Verify Fluent Bit finished uploading before stopping the collector.
2. Inspect `helm list -A`, then uninstall only releases you created:

```bash
helm list -A
helm uninstall incident -n log-generators     # if installed
helm uninstall fluent-bit -n logging          # after uploads finish
# Uninstall other simulator releases (e.g. s3-test) if present
kubectl delete namespace log-generators --ignore-not-found
kubectl delete namespace logging --ignore-not-found
```

3. Destroy the Terraform-managed resources:

```bash
MY_IP=$(curl -4 -fsS https://checkip.amazonaws.com | tr -d '\n')
terraform -chdir=terraform plan -destroy -var="admin_cidr=${MY_IP}/32"
terraform -chdir=terraform destroy -var="admin_cidr=${MY_IP}/32"
terraform -chdir=terraform state list
```

4. Verify the correct **AWS account and region** are still selected and check the AWS Console / CLI for leftovers such as EKS clusters, EC2 instances, load balancers, EBS volumes, ECR repositories, S3 buckets and CloudWatch log groups. **Terraform only deletes resources recorded in its state**; manually created resources can remain. A CloudFormation template bucket, if present, is *not automatically part of this lab*.

**Do not delete** your Terraform source, Helm charts, Dockerfile, Git repository, or `.terraform.lock.hcl`. Do **not commit** `.terraform/`, `.tfstate`, credentials, private keys, or exported logs to a public repository. Local Terraform state must be protected and backed up securely.

## Important notes

- **Not production architecture.** One EC2 node, public networking, local offset state and a single workload namespace are intentional lab simplifications. This is not a high-availability deployment.
- **Real AWS costs remain.** No NAT gateway is created, but EKS hourly control-plane, EC2 compute, public IPv4, EBS, S3 storage/requests, and any other enabled AWS services may incur charges. Use standard-support Kubernetes versions and destroy the cluster after use.
- **Repository snapshot caveat.** The uploaded Terraform is configured for `kubernetes_version = "1.37"`, EKS module `~> 21.0`, AWS provider `~> 6.0`, `us-east-1`, and one `t3.small` on public subnets. Verify version compatibility and regional availability at deployment time.
- **IAM policy must be corrected.** See [the fix above](#2--fix-the-fluent-bit-s3-iam-policy). The supplied source has bucket-level S3 actions placed against an object ARN in one statement.
- **Log identity.** Pod labels distinguish the three Jobs; actual node/pod metadata comes from the Fluent Bit Kubernetes enrichment filter. All three simulator commands are `logsim-app`, not real business service implementations.
- **Error ratios are not exact.** `error-storm` does not provide a configurable 70% error ratio. Inspect the generated event distribution rather than assuming a chosen severity mix.
- **Read offsets are node-local.** The Tail DB and S3 buffer are stored on the EC2 worker. Restart on the *same* node may recover; node replacement or `terraform destroy` removes state and pending uploads.
- **Delivery is not exactly once.** Restart, retry, source rotation, and buffered upload timing can produce missing or duplicate records. Reconcile observed events against generator counts.
- **JSON-only pipeline.** The current Fluent Bit grep filter accepts lines starting with `{`; it can exclude native MySQL/PostgreSQL/RabbitMQ and other text formats. Dedicated parsers or a new generator are needed for those future sources.
- **S3 retention and deletion.** `terraform/s3.tf` sets one-day expiration for `expanso/`, and `force_destroy = true` deletes everything in the bucket on destroy; do not store valuable data there.
- **Image reproducibility.** The Dockerfile installs Expanso directly from a Git branch, not a pinned SHA; pin upstream revisions and base-image digests before using this beyond a disposable lab.
- **Helm workload changes.** A Job's pod template is effectively immutable. For a new rate/count/seed experiment, use a new release name or uninstall/reinstall rather than upgrading an existing completed Job.

## Next steps (not implemented)

Introduce real distinct formats (MySQL, RabbitMQ, Elasticsearch, PostgreSQL), standardize event fields, add measurable error ratios, deploy on two nodes for true multi-node collection, implement deduplication and incident correlation, and add a query/analysis layer. These are **future work**, not current capabilities.

## References

- [Expanso Log Simulators](https://github.com/expanso-io/log-simulators)
- [Terraform AWS EKS module](https://github.com/terraform-aws-modules/terraform-aws-eks)
- [Fluent Bit Helm chart](https://github.com/fluent/helm-charts/tree/main/charts/fluent-bit)
- [Fluent Bit S3 output](https://docs.fluentbit.io/manual/pipeline/outputs/s3)
- [AWS EKS pricing](https://aws.amazon.com/eks/pricing/)
- [AWS ECR pricing](https://aws.amazon.com/ecr/pricing/)

---

*Documentation reflects the uploaded `ia-logs.zip` repository snapshot (24 November 2026). Commands are implementation guidance; they were not executed against your AWS account while creating this documentation.*
