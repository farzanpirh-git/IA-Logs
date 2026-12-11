resource "aws_iam_role" "fluentbit" {
  name               = "ia-logs-fluentbit-s3"
  assume_role_policy = data.aws_iam_policy_document.pod_identity.json
}

resource "aws_eks_pod_identity_association" "fluentbit" {
  cluster_name    = module.eks.cluster_name
  namespace       = "logging"
  service_account = "fluent-bit"
  role_arn        = aws_iam_role.fluentbit.arn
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

