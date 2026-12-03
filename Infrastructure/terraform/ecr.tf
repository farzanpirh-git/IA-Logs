
resource "aws_ecr_repository" "logsim" {
  name = "ia-logs/logsim"

  # Suitable for our disposable test environment.
  # Terraform can delete the repository even with images.
  force_delete = true

  image_tag_mutability = "MUTABLE"

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = {
    Project     = "ia-logs"
    Environment = "test"
  }
}

