# Add to terraform/archive/ alongside the existing AWS provider.
variable "logan_sqs_bucket_name" {
  description = "Name of the existing archive bucket in the same AWS account and region."
  type        = string
}

variable "logan_sqs_queue_name" {
  description = "Name of the standard SQS queue for completed LogAn batches."
  type        = string
  default     = "ia-logs-logan-completions"

  validation {
    condition     = can(regex("^[A-Za-z0-9_-]{1,76}$", var.logan_sqs_queue_name))
    error_message = "Use 1-76 letters, digits, hyphens, or underscores."
  }
}

variable "logan_sqs_manage_notification" {
  description = "Enable only when this file owns the bucket's entire notification configuration."
  type        = bool
  default     = false
}

variable "logan_sqs_worker_role_name" {
  description = "Optional name of the backend worker IAM role to attach the read/consume policy to."
  type        = string
  default     = null
}

data "aws_partition" "logan_sqs" {}
data "aws_caller_identity" "logan_sqs" {}

locals {
  logan_archive_bucket_arn = "arn:${data.aws_partition.logan_sqs.partition}:s3:::${var.logan_sqs_bucket_name}"
  logan_processed_prefix   = "processed/logan/"
  logan_raw_prefix         = "raw/logsynth/"
}

resource "aws_sqs_queue" "logan_dead_letter" {
  name                      = "${var.logan_sqs_queue_name}-dlq"
  message_retention_seconds = 1209600 # 14 days
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "logan_completions" {
  name                       = var.logan_sqs_queue_name
  receive_wait_time_seconds  = 20
  visibility_timeout_seconds = 300
  message_retention_seconds  = 604800 # 7 days
  sqs_managed_sse_enabled    = true

  redrive_policy      = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.logan_dead_letter.arn
    maxReceiveCount     = 5
  })
}

resource "aws_sqs_queue_redrive_allow_policy" "logan_dead_letter" {
  queue_url = aws_sqs_queue.logan_dead_letter.id

  redrive_allow_policy = jsonencode({
    redrivePermission    = "byQueue"
    sourceQueueArns      = [aws_sqs_queue.logan_completions.arn]
  })
}

data "aws_iam_policy_document" "logan_s3_to_sqs" {
  statement {
    sid       = "AllowArchiveBucketToPublish"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.logan_completions.arn]

    principals {
      type        = "Service"
      identifiers = ["s3.amazonaws.com"]
    }

    condition {
      test     = "ArnEquals"
      variable = "aws:SourceArn"
      values   = [local.logan_archive_bucket_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.logan_sqs.account_id]
    }
  }
}

resource "aws_sqs_queue_policy" "logan_completions" {
  queue_url = aws_sqs_queue.logan_completions.id
  policy    = data.aws_iam_policy_document.logan_s3_to_sqs.json
}

resource "aws_s3_bucket_notification" "logan_completions" {
  count  = var.logan_sqs_manage_notification ? 1 : 0
  bucket = var.logan_sqs_bucket_name

  queue {
    id            = "logan-completed-batches"
    queue_arn     = aws_sqs_queue.logan_completions.arn
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = local.logan_processed_prefix
    filter_suffix = "/_SUCCESS.json"
  }

  depends_on = [aws_sqs_queue_policy.logan_completions]
}

data "aws_iam_policy_document" "logan_worker" {
  statement {
    sid     = "ConsumeLogAnCompletions"
    actions = [
      "sqs:ChangeMessageVisibility",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
      "sqs:ReceiveMessage",
    ]
    resources = [aws_sqs_queue.logan_completions.arn]
  }

  statement {
    sid       = "ReadArchiveObjects"
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = [
      "${local.logan_archive_bucket_arn}/${local.logan_raw_prefix}*",
      "${local.logan_archive_bucket_arn}/${local.logan_processed_prefix}*",
    ]
  }
}

resource "aws_iam_policy" "logan_worker" {
  name        = "${var.logan_sqs_queue_name}-worker"
  description = "Read LogAn batch files from S3 and consume completion messages."
  policy      = data.aws_iam_policy_document.logan_worker.json
}

resource "aws_iam_role_policy_attachment" "logan_worker" {
  count      = var.logan_sqs_worker_role_name == null ? 0 : 1
  role       = var.logan_sqs_worker_role_name
  policy_arn = aws_iam_policy.logan_worker.arn
}

output "logan_sqs_queue_url" {
  value       = aws_sqs_queue.logan_completions.id
  description = "Queue URL for the Python worker's SQS_QUEUE_URL environment variable."
}

output "logan_sqs_queue_arn" {
  value       = aws_sqs_queue.logan_completions.arn
  description = "Destination ARN for the LogAn completion notification."
}

output "logan_sqs_dlq_url" {
  value       = aws_sqs_queue.logan_dead_letter.id
  description = "Dead-letter queue URL for failed imports."
}

output "logan_sqs_worker_policy_arn" {
  value       = aws_iam_policy.logan_worker.arn
  description = "Attach to the backend worker IAM role when the backend is deployed."
}
