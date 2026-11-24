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

data "aws_iam_policy_document" "fluentbit_s3" {
  statement {
    effect = "Allow"

    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket"
    ]

    resources = [
      aws_s3_bucket.logs.arn
    ]
  }

  statement {
    effect = "Allow"

    #actions = [
    #  "s3:PutObject",
    #  "s3:AbortMultipartUpload",
    #  "s3:ListBucketMultipartUploads",
    #  "s3:ListMultipartUploadParts"
    #]

    # Bucket-level actions
    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket",
      "s3:ListBucketMultipartUploads"
   ]

   # Object-level actions
   actions = [
     "s3:PutObject",
     "s3:AbortMultipartUpload",
     "s3:ListMultipartUploadParts"
   ]

    resources = [
      "${aws_s3_bucket.logs.arn}/expanso/*"
    ]
  }
}

resource "aws_iam_role_policy" "fluentbit_s3" {
  name = "fluentbit-s3-write"

  role = aws_iam_role.fluentbit.id

  policy = data.aws_iam_policy_document.fluentbit_s3.json
}

