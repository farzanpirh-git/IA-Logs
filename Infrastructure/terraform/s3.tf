
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "logs" {
  bucket = "ia-logs-${data.aws_caller_identity.current.account_id}-us-east-1"

  # TEST ONLY: delete bucket even if it contains logs
  force_destroy = true

  tags = {
    Project     = "ia-logs"
    Environment = "test"
  }
}

resource "aws_s3_bucket_public_access_block" "logs" {
  bucket = aws_s3_bucket.logs.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id

  rule {
    id     = "delete-test-logs"
    status = "Enabled"

    filter {
      prefix = "expanso/"
    }

    expiration {
      days = 1
    }
  }
}

