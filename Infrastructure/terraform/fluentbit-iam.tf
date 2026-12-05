locals {
  eks_oidc_issuer = replace(
    module.eks.cluster_oidc_issuer_url,
    "https://",
    ""
  )
}

data "aws_iam_policy_document" "fluentbit_assume" {
  statement {
    effect = "Allow"

    actions = [
      "sts:AssumeRoleWithWebIdentity"
    ]

    principals {
      type = "Federated"
      identifiers = [
        module.eks.oidc_provider_arn
      ]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.eks_oidc_issuer}:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.eks_oidc_issuer}:sub"
      values = [
        "system:serviceaccount:logging:fluent-bit"
      ]
    }
  }
}

resource "aws_iam_role" "fluentbit" {
  name = "ia-logs-fluentbit-s3"

  assume_role_policy = (
    data.aws_iam_policy_document.fluentbit_assume.json
  )
}

data "aws_s3_bucket" "archive" {
  bucket = var.archive_bucket_name
}

data "aws_iam_policy_document" "fluentbit_s3" {
  statement {
    sid       = "WriteLogSynthObjects"
    actions   = ["s3:PutObject"]
    resources = ["${data.aws_s3_bucket.archive.arn}/raw/logsynth/cluster=${module.eks.cluster_name}/*"]
  }
}

resource "aws_iam_role_policy" "fluentbit_s3" {
  name = "fluentbit-s3-write"

  role = aws_iam_role.fluentbit.id

  policy = data.aws_iam_policy_document.fluentbit_s3.json
}

