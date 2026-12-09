variable "aws_region" {
  description = "AWS region for S3, SQS, and SES."
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix for this independent test stack."
  type        = string
  default     = "ia-logs-m4"

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,21}[a-z0-9]$", var.name_prefix))
    error_message = "Use 3 to 23 lowercase letters, digits, or hyphens. Start and end with a letter or digit."
  }
}

variable "archive_bucket_name" {
  description = "Optional globally unique new bucket name. The default includes the account ID and region."
  type        = string
  default     = null
}

variable "raw_retention_days" {
  description = "Initial expiration in days for raw logs."
  type        = number
  default     = 30

  validation {
    condition     = var.raw_retention_days >= 1 && floor(var.raw_retention_days) == var.raw_retention_days
    error_message = "Raw retention must be a positive whole number of days."
  }
}

variable "processed_retention_days" {
  description = "Initial expiration in days for processed Parquet and manifests."
  type        = number
  default     = 30

  validation {
    condition     = var.processed_retention_days >= 1 && floor(var.processed_retention_days) == var.processed_retention_days
    error_message = "Processed retention must be a positive whole number of days."
  }
}

variable "ses_sender_email" {
  description = "Email address you control for sending SES alerts."
  type        = string

  validation {
    condition     = can(regex("^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$", var.ses_sender_email))
    error_message = "Enter a complete SES sender email address."
  }
}

variable "ses_sandbox_recipient_emails" {
  description = "Optional additional email identities for sandbox recipients. Each address receives a verification email."
  type        = set(string)
  default     = []

  validation {
    condition     = alltrue([for email in var.ses_sandbox_recipient_emails : can(regex("^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$", email))])
    error_message = "Each SES sandbox recipient must be a complete email address."
  }
}

variable "backend_role_name" {
  description = "Optional existing IAM role name to attach the backend policy to. Leave unset for the first Mac test."
  type        = string
  default     = null
}

variable "raw_logan_lambda_arn" {
  description = "Optional existing LogAn Lambda ARN. Null keeps the raw-log trigger disabled, including during state recovery."
  type        = string
  default     = null
}

variable "raw_logan_cluster" {
  description = "Cluster segment in the raw-log prefix when the optional LogAn trigger is enabled."
  type        = string
  default     = "eks-log-test"
}
