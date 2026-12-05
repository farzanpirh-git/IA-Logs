# IA-Logs · S3, SQS, and SES

Use this standalone Terraform root for a fresh Milestone 4 test in `us-east-1`. The archive bucket, two queues, SES identities, and backend IAM policy have their own Terraform state. The existing archive root and earlier SQS-only file are separate configurations. Keep this folder separate from both.

| File | Purpose |
|---|---|
| `s3.tf` | Private, encrypted archive bucket. Seeds independent 30-day raw and processed expiration rules. Sends an S3 notification for completed LogAn manifest uploads. |
| `sqs.tf` | Standard completion queue, dead-letter queue, and a bucket-scoped S3 publishing policy. The worker starts with 20-second long polling and a five-minute visibility timeout. |
| `ses.tf` | SES sender identity and optional sandbox recipient identities. |
| `iam.tf` | Read archive objects, consume completion messages, manage archive lifecycle rules, and send from the verified sender address. Optionally attaches the policy to an existing backend role. |
| `versions.tf`, `variables.tf`, `outputs.tf` | Provider configuration, inputs, and integration values. |

## 1. Configure and plan

Run from this folder on your Mac. Use your existing AWS CLI profile and confirm the account before planning. Set `AWS_PROFILE` first if you use a named profile.

```bash
cp -n terraform.tfvars.example terraform.tfvars
open -e terraform.tfvars
```

In `terraform.tfvars`, enter an email address you control under `ses_sender_email` and save the file. For the first SES test, use that same inbox as the recipient. Add separate recipients only if you want them to receive SES verification requests. Keep state, the plan, and your local `terraform.tfvars` out of Git.

```bash
aws sts get-caller-identity
terraform init
terraform fmt
terraform validate
terraform plan -out=services.tfplan
```

**Expected:** A new test bucket, two SQS queues, an SES sender identity, and a backend IAM policy. If the proposed bucket or SES identity already exists in your account, resolve its Terraform ownership before applying. Review the plan and confirm the resources belong to this test stack.

## 2. Apply and get the backend values

```bash
terraform apply services.tfplan

IA_LOGS_AWS_REGION="$(terraform output -raw aws_region)"
IA_LOGS_ARCHIVE_BUCKET="$(terraform output -raw archive_bucket_name)"
IA_LOGS_QUEUE_URL="$(terraform output -raw sqs_queue_url)"
IA_LOGS_SES_SENDER="$(terraform output -raw ses_sender_email)"
terraform output -raw backend_iam_policy_arn
```

**Expected:** The identity is created and SES sends a verification link. Click the link in your inbox. The other resources can be used while you verify SES.

Use the outputs for the worker's region, archive bucket, queue URL, and SES sender settings. For the Mac test, connect the worker with an AWS profile or role that has these permissions. For EKS, attach the policy to the backend workload role and use the cluster's workload identity setup. The Terraform policy does not grant the operator permission to upload the backup. Use the deployment or restore operator's own upload permissions for that step.

The initial expiration rules are 30 days. For later changes, use the backend's retention settings. Have the backend match the rule IDs in `archive_lifecycle_rule_ids` and preserve other rules. Terraform ignores later changes to the bucket's rule list so a future plan does not reset the Settings values.

## 3. Restore S3 and test SQS

Run the following after Terraform has applied the notification. Substitute the path to your existing downloaded ZIP.

```bash
IA_LOGS_SAMPLE_ZIP="../archive-backup-20261201104735.zip"

python3 restore-logan-archive.py "$IA_LOGS_SAMPLE_ZIP" \
  --bucket "$IA_LOGS_ARCHIVE_BUCKET" --region "$IA_LOGS_AWS_REGION"

python3 restore-logan-archive.py "$IA_LOGS_SAMPLE_ZIP" \
  --bucket "$IA_LOGS_ARCHIVE_BUCKET" --region "$IA_LOGS_AWS_REGION" --apply

aws sqs get-queue-attributes --region "$IA_LOGS_AWS_REGION" \
  --queue-url "$IA_LOGS_QUEUE_URL" \
  --attribute-names ApproximateNumberOfMessages RedrivePolicy
```

**Expected:** 16 raw log objects, 12 Parquet objects, and 6 completion manifests. The restore uploads the manifests last, with current input object identifiers. SQS should receive the manifest notifications and may also contain an S3 test message. Leave email in capture mode for the first import. Use a separate test SQLite database and verify the full sample adds 63,000 events and a retry does not double-count them.

## 4. Verify SES and optionally send one message

```bash
aws sesv2 get-email-identity --region "$IA_LOGS_AWS_REGION" \
  --email-identity "$IA_LOGS_SES_SENDER"   --query VerifiedForSendingStatus --output text
```

When the result is `True`, the following command sends a single email to the sender inbox you verified. Run it only when you want to send that test message.

```bash
aws ses send-email --region "$IA_LOGS_AWS_REGION" \
  --from "$IA_LOGS_SES_SENDER" --to "$IA_LOGS_SES_SENDER" \
  --subject "IA-Logs SES smoke test" \
  --text "One test message from the IA-Logs Milestone 4 stack."
```

**Expected:** SES returns a message ID. Check the inbox for delivery. In the SES sandbox, verify any additional recipient in the same region before sending to it.

## Cleanup

Back up any logs you need and empty the test bucket before destroying this Terraform root. The bucket has `force_destroy = false`, so Terraform cannot automatically discard its objects. Review a destroy plan before applying it.

[Terraform S3 notifications](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/s3_bucket_notification) · [S3 destination permissions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/grant-destinations-permissions-to-s3.html) · [SES sandbox](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html)
