resource "aws_ecr_repository" "workload" {
  for_each = toset(["logsim", "logan", "backend", "frontend", "gemma"])

  name                 = "ia-logs/${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = { Project = "ia-logs", Environment = "test" }
}
