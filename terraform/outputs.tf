output "logsim_ecr_url" {
  description = "ECR repository URL for Expanso simulator"
  value       = aws_ecr_repository.logsim.repository_url
}

output "logs_bucket_name" {
  description = "S3 bucket for Expanso logs"
  value       = aws_s3_bucket.logs.id
}

output "fluentbit_role_arn" {
  value = aws_iam_role.fluentbit.arn
}
