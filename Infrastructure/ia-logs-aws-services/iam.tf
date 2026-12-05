data "aws_iam_policy_document" "backend" {
  statement {
    sid     = "ConsumeLogAnCompletions"
    actions = [
      "sqs:ChangeMessageVisibility",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
      "sqs:ReceiveMessage",
    ]
    resources = [aws_sqs_queue.completions.arn]
  }

  statement {
    sid       = "ReadArchiveObjects"
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = [
      "${aws_s3_bucket.archive.arn}/${local.raw_prefix}*",
      "${aws_s3_bucket.archive.arn}/${local.processed_prefix}*",
    ]
  }

  statement {
    sid       = "ListArchivePrefixes"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.archive.arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["${local.raw_prefix}*", "${local.processed_prefix}*"]
    }
  }

  statement {
    sid       = "ManageArchiveRetention"
    actions   = ["s3:GetLifecycleConfiguration", "s3:PutLifecycleConfiguration"]
    resources = [aws_s3_bucket.archive.arn]
  }

  statement {
    sid       = "SendFromVerifiedIdentity"
    actions   = ["ses:SendEmail", "ses:SendRawEmail"]
    resources = [local.ses_sender_identity_arn]

    condition {
      test     = "StringEquals"
      variable = "ses:FromAddress"
      values   = [aws_sesv2_email_identity.sender.email_identity]
    }
  }
}

resource "aws_iam_policy" "backend" {
  name        = "${var.name_prefix}-backend"
  description = "Scoped archive, queue, retention, and SES permissions for IA-Logs."
  policy      = data.aws_iam_policy_document.backend.json
}

resource "aws_iam_role_policy_attachment" "backend" {
  count      = var.backend_role_name == null ? 0 : 1
  role       = var.backend_role_name
  policy_arn = aws_iam_policy.backend.arn
}
