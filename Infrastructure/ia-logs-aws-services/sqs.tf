resource "aws_sqs_queue" "dead_letter" {
  name                      = "${var.name_prefix}-logan-dlq"
  message_retention_seconds = 1209600
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "completions" {
  name                       = "${var.name_prefix}-logan-completions"
  receive_wait_time_seconds  = 20
  visibility_timeout_seconds = 300
  message_retention_seconds  = 604800
  sqs_managed_sse_enabled    = true

  redrive_policy      = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead_letter.arn
    maxReceiveCount     = 5
  })
}

resource "aws_sqs_queue_redrive_allow_policy" "dead_letter" {
  queue_url = aws_sqs_queue.dead_letter.id

  redrive_allow_policy = jsonencode({
    redrivePermission    = "byQueue"
    sourceQueueArns      = [aws_sqs_queue.completions.arn]
  })
}

data "aws_iam_policy_document" "s3_to_sqs" {
  statement {
    sid       = "AllowArchiveEvents"
    actions   = ["sqs:SendMessage"]
    resources = [aws_sqs_queue.completions.arn]

    principals {
      type        = "Service"
      identifiers = ["s3.amazonaws.com"]
    }

    condition {
      test     = "ArnEquals"
      variable = "aws:SourceArn"
      values   = [aws_s3_bucket.archive.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }
}

resource "aws_sqs_queue_policy" "completions" {
  queue_url = aws_sqs_queue.completions.id
  policy    = data.aws_iam_policy_document.s3_to_sqs.json
}
