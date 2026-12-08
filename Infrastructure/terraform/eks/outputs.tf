output "logsim_ecr_url" {
  description = "ECR repository URL for the LogSynth image"
  value       = aws_ecr_repository.workload["logsim"].repository_url
}

output "cluster_name" {
  value = module.eks.cluster_name
}

output "logs_bucket_name" {
  value = data.aws_s3_bucket.archive.id
}

output "fluentbit_role_arn" {
  value = aws_iam_role.fluentbit.arn
}

output "fluentbit_values" {
  description = "Helm values for Fluent Bit with the archive and IRSA settings"
  value = yamlencode({
    serviceAccount = {
      annotations = {
        "eks.amazonaws.com/role-arn" = aws_iam_role.fluentbit.arn
      }
    }
    env = [
      { name = "ARCHIVE_BUCKET", value = data.aws_s3_bucket.archive.id },
      { name = "ARCHIVE_REGION", value = var.aws_region },
      { name = "CLUSTER_NAME", value = module.eks.cluster_name },
      { name = "NODE_NAME", valueFrom = { fieldRef = { fieldPath = "spec.nodeName" } } }
    ]
  })
}

output "ecr_urls" {
  value = { for name, repository in aws_ecr_repository.workload : name => repository.repository_url }
}

output "aws_region" {
  value = var.aws_region
}
