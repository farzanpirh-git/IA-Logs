output "aws_region" {
  value = var.aws_region
}

output "archive_bucket_name" {
  value = aws_s3_bucket.archive.bucket
}

output "raw_prefix" {
  value = local.raw_prefix
}

output "processed_prefix" {
  value = local.processed_prefix
}

output "archive_lifecycle_rule_ids" {
  description = "Rule IDs the backend can use to update each expiration policy."
  value       = {
    raw         = local.raw_rule_id
    processed   = local.processed_rule_id
  }
}

output "sqs_queue_url" {
  value = aws_sqs_queue.completions.id
}

output "sqs_queue_arn" {
  value = aws_sqs_queue.completions.arn
}

output "sqs_dlq_url" {
  value = aws_sqs_queue.dead_letter.id
}

output "ses_sender_email" {
  value = aws_sesv2_email_identity.sender.email_identity
}

output "backend_iam_policy_arn" {
  value = aws_iam_policy.backend.arn
}
