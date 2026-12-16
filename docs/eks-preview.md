# AWS and EKS deployment preview

The EKS preview runs FastAPI and the queue worker in a single backend pod with a persistent SQLite volume. It uses Fluent Bit to ship Kubernetes logs to S3, LogAn Lambda to publish Parquet and a completion manifest, and SQS to deliver manifest references to the IA-Logs worker. A separate frontend serves the dashboard, and an internal Gemma endpoint supports chat. Terraform validation and Helm lint and render passed for the release. A fresh packaged rollout, runtime Pod Identity and live SES delivery still need validation.

## Prepare the lab

- Use AWS CLI v2, Docker with Buildx, Terraform 1.5.7 or newer, Helm 3, kubectl and Python 3. Use your own AWS account configuration, region and dedicated permissions. The existing lab build targets Linux amd64.
- Use the `Infrastructure/terraform/services` root for the archive bucket, notification, SQS queue and dead-letter queue, and SES identity. Use `Infrastructure/terraform/eks` for the cluster, node groups, ECR, LogAn Lambda, and workload identity. If reusing services, retain their existing Terraform state and inputs.
- Use the example Terraform inputs and Helm values to provide your own image references, archive paths, queue, role bindings and chat endpoint. Pin images by digest after building. Keep state, rendered secrets, credentials and local values in private storage.
- Create a non-default bootstrap credential for the backend migration init container using a Kubernetes Secret. Use EKS Pod Identity for the backend, EBS CSI and Fluent Bit workloads. Start with capture delivery. Use port forwarding for lab review and configure HTTPS and same-origin routing for any externally reachable installation.

## Review configuration before provisioning

From the repository root, with your own private inputs:

```sh
terraform -chdir=Infrastructure/terraform/services init
terraform -chdir=Infrastructure/terraform/services validate
terraform -chdir=Infrastructure/terraform/services plan

terraform -chdir=Infrastructure/terraform/eks init
terraform -chdir=Infrastructure/terraform/eks validate
terraform -chdir=Infrastructure/terraform/eks plan

helm lint Infrastructure/helm/ia-logs -f Infrastructure/helm/ia-logs/values.lab.yaml.example
helm lint Infrastructure/helm/log-simulator --set image.repository=example.invalid/logsim --set image.tag=preview
```

## Deployment order

1. Review the services plan in the intended account and region. Keep `raw_logan_lambda_arn = null` for initial bring-up. The services root still configures the processed-manifest notification to SQS.
2. Reserve the ECR repositories before creating the cluster. Build the five lab workload images for Linux amd64 and use unique immutable tags. The backend uses Docker target `eks`. The frontend uses `API_ORIGIN=http://ia-logs-backend:8000` at build time. Pass the LogAn manifest digest as `logan_image_digest` for Lambda.
3. Create the app namespace, nonsecret ConfigMaps and private bootstrap Secret. The Secret needs the `bootstrap-admin-password` key. Use the [application values](../Infrastructure/helm/ia-logs/values.lab.yaml.example) and [backend configuration template](../Infrastructure/helm/ia-logs/backend.configmap.env.example) to bind the installed chart. Keep capture enabled.
4. Render the Fluent Bit values from Terraform's `fluentbit_values` output. Deploy the Fluent Bit Helm chart at version 0.59.0 in `logging`, then deploy the optional LogSynth chart in `log-generators`. If migrating an existing service account, review the Pod Identity association and old role annotation before restarting the collector.
5. **Invoke LogAn manually first.** With the raw trigger disabled, invoke Lambda synchronously with one S3 `ObjectCreated` record for a selected synthetic raw object. Use the archive bucket, the URL-encoded object key, ETag and size. Wait for both Parquet files and `_SUCCESS.json`, then confirm the SQS worker imported that batch. Repeat one object at a time to stay within the lab quota. Review a separate services plan before enabling automatic raw processing so the completion notification is preserved. [Lambda event handler](../Infrastructure/logan-lambda/handler.py)

## Verify and operate

On the intended Kubernetes context, use `kubectl -n ia-logs get pods,pvc` to check app readiness and persistent storage. Use `kubectl -n ia-logs port-forward svc/ia-logs-frontend 3102:3000` to reach the dashboard over loopback. After the first collector upload, confirm that seven synthetic services are visible and that source fields and event times survived import. Replay one completed manifest and compare counts for that same batch while generators continue to run. Before considering SES, capture a digest and verify the incident link.

| Symptom or concern | Check |
| --- | --- |
| Raw logs missing | Check generator pods, Fluent Bit selection and upload interval, and S3 write permissions. |
| Raw logs present, manifest missing | Check LogAn Lambda logs, raw notification filters and the LogAn failure queue. |
| Manifests present, dashboard empty | Check the completion queue and its dead-letter queue, worker logs, manifest prefix policy and the dashboard's UTC scope. |
| Log data retention | Manage raw and processed object lifecycle in Terraform and review changes to existing rules. SQLite retention settings describe the desired window. Verify the expiry workflow separately before relying on it. |
| Backups | Use SQLite's online backup API in the backend pod, copy the snapshot to protected storage and run `PRAGMA integrity_check;` on the copy. Retain the deployment inputs and Terraform state separately. |
| Alerts | Check the threshold, window, recipient and outbox status. Keep local capture for acceptance. SES is a separately configured delivery path and requires a verified sender and appropriate SES access. |

SQLite uses one persistent volume attached to the backend pod. A single-replica, AZ-bound lab setup has downtime and failover constraints.

## Tear down the lab

Stop generators first and allow the collector, LogAn and the worker to drain. Back up SQLite and verify the copy before removing Kubernetes releases or persistent storage. Disable the raw Lambda notification while preserving the completion notification and review that Terraform plan before deleting the EKS resources. Keep the services root and state if you intend to retain the archive, queue or SES identity. Check for retained storage and registries after teardown.
