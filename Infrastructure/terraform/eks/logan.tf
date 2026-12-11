data "aws_caller_identity" "current" {}

locals {
  logan_enabled = var.logan_image_digest != null
  logan_name    = "${module.eks.cluster_name}-logan"
  logan_input   = "raw/logsynth/cluster=${module.eks.cluster_name}/"
  logan_output  = "processed/logan/cluster=${module.eks.cluster_name}/"
}

resource "aws_cloudwatch_log_group" "logan" {
  count             = local.logan_enabled ? 1 : 0
  name              = "/aws/lambda/${local.logan_name}"
  retention_in_days = 7
}

resource "aws_sqs_queue" "logan_failures" {
  count                     = local.logan_enabled ? 1 : 0
  name                      = "${local.logan_name}-raw-failures"
  sqs_managed_sse_enabled   = true
  message_retention_seconds = 1209600
}

resource "aws_iam_role" "logan" {
  count = local.logan_enabled ? 1 : 0
  name  = "${local.logan_name}-continuous"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "logan" {
  count = local.logan_enabled ? 1 : 0
  name  = "archive-logs-failures"
  role  = aws_iam_role.logan[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Action    = ["s3:ListBucket"]
        Resource  = data.aws_s3_bucket.archive.arn
        Condition = { StringLike = { "s3:prefix" = "${local.logan_output}*" } }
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
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = aws_sqs_queue.logan_failures[0].arn
      },
    ]
  })
}

resource "aws_lambda_function" "logan" {
  count                          = local.logan_enabled ? 1 : 0
  function_name                  = local.logan_name
  package_type                   = "Image"
  image_uri                      = "${aws_ecr_repository.workload["logan"].repository_url}@${var.logan_image_digest}"
  architectures                  = ["x86_64"]
  role                           = aws_iam_role.logan[0].arn
  memory_size                    = 3008
  timeout                        = 300
  reserved_concurrent_executions = -1

  ephemeral_storage { size = 2048 }

  environment {
    variables = {
      ARCHIVE_BUCKET     = data.aws_s3_bucket.archive.id
      CLUSTER_NAME       = module.eks.cluster_name
      LOGAN_IMAGE_DIGEST = var.logan_image_digest
    }
  }

  depends_on = [aws_iam_role_policy.logan]
}

resource "aws_lambda_function_event_invoke_config" "logan" {
  count                        = local.logan_enabled ? 1 : 0
  function_name                = aws_lambda_function.logan[0].function_name
  maximum_event_age_in_seconds = 3600
  maximum_retry_attempts       = 2

  destination_config {
    on_failure { destination = aws_sqs_queue.logan_failures[0].arn }
  }
}

resource "aws_lambda_permission" "archive" {
  count          = local.logan_enabled ? 1 : 0
  statement_id   = "AllowRawArchiveNotifications"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.logan[0].function_name
  principal      = "s3.amazonaws.com"
  source_arn     = data.aws_s3_bucket.archive.arn
  source_account = data.aws_caller_identity.current.account_id
}

output "logan_function_arn" {
  value      = one(aws_lambda_function.logan[*].arn)
  depends_on = [aws_lambda_permission.archive, aws_lambda_function_event_invoke_config.logan]
}

output "logan_failure_queue_url" {
  value = one(aws_sqs_queue.logan_failures[*].url)
}
