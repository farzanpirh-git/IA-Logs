variable "logan_image_digest" {
  description = "Digest of the logAN image in the lab ECR repository. Leave null until the image is pushed."
  type        = string
  default     = null

  validation {
    condition     = var.logan_image_digest == null || can(regex("^sha256:[a-f0-9]{64}$", var.logan_image_digest))
    error_message = "Use an ECR image digest in sha256:<64 lowercase hex characters> format."
  }
}

locals {
  logan_enabled  = var.logan_image_digest != null
  logan_name     = "${module.eks.cluster_name}-logan"
  logan_input    = "raw/logsynth/cluster=${module.eks.cluster_name}/"
  logan_output   = "processed/logan/cluster=${module.eks.cluster_name}/"
  logan_log_path = "/aws/lambda/${local.logan_name}"
}

resource "aws_cloudwatch_log_group" "logan" {
  count             = local.logan_enabled ? 1 : 0
  name              = local.logan_log_path
  retention_in_days = 7
}

resource "aws_iam_role" "logan" {
  count = local.logan_enabled ? 1 : 0
  name  = "${local.logan_name}-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "logan" {
  count = local.logan_enabled ? 1 : 0
  name  = "archive-and-cloudwatch"
  role  = aws_iam_role.logan[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Action    = ["s3:ListBucket"]
        Resource  = data.aws_s3_bucket.archive.arn
        Condition = { StringEquals = { "s3:prefix" = local.logan_input } }
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${data.aws_s3_bucket.archive.arn}/${local.logan_input}*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = "${data.aws_s3_bucket.archive.arn}/${local.logan_output}*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.logan[0].arn}:log-stream:*"
      }
    ]
  })
}

resource "aws_lambda_function" "logan" {
  count = local.logan_enabled ? 1 : 0

  function_name = local.logan_name
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.logsim.repository_url}@${var.logan_image_digest}"
  architectures = ["x86_64"]
  role          = aws_iam_role.logan[0].arn
  memory_size   = 3008
  timeout       = 900

  ephemeral_storage {
    size = 2048
  }

  environment {
    variables = {
      ARCHIVE_BUCKET     = data.aws_s3_bucket.archive.id
      CLUSTER_NAME       = module.eks.cluster_name
      LOGAN_IMAGE_DIGEST = var.logan_image_digest
    }
  }

  depends_on = [aws_iam_role_policy.logan]
}

output "logan_function_name" {
  value = one(aws_lambda_function.logan[*].function_name)
}
