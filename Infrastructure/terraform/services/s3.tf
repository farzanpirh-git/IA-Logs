resource "aws_s3_bucket" "archive" {
  bucket        = local.archive_bucket_name
  force_destroy = false
}

resource "aws_s3_bucket_ownership_controls" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "archive" {
  bucket = aws_s3_bucket.archive.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    id     = local.raw_rule_id
    status = "Enabled"

    filter {
      prefix = local.raw_prefix
    }

    expiration {
      days = var.raw_retention_days
    }
  }

  rule {
    id     = local.processed_rule_id
    status = "Enabled"

    filter {
      prefix = local.processed_prefix
    }

    expiration {
      days = var.processed_retention_days
    }
  }

  lifecycle {
    # Terraform seeds the rules. The backend owns retention settings after provisioning.
    ignore_changes = [rule]
  }
}

resource "aws_s3_bucket_notification" "archive" {
  bucket = aws_s3_bucket.archive.id

  queue {
    id            = "logan-completed-batches"
    queue_arn     = aws_sqs_queue.completions.arn
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = local.processed_prefix
    filter_suffix = "/_SUCCESS.json"
  }

  dynamic "lambda_function" {
    for_each = var.raw_logan_lambda_arn == null ? [] : [var.raw_logan_lambda_arn]
    content {
      id                  = "continuous-raw-logs-to-logan"
      lambda_function_arn = lambda_function.value
      events              = ["s3:ObjectCreated:*"]
      filter_prefix       = "${local.raw_prefix}cluster=${var.raw_logan_cluster}/"
      filter_suffix       = ".log"
    }
  }

  depends_on = [aws_sqs_queue_policy.completions]
}
