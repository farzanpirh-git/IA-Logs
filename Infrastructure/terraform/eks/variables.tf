variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "admin_cidr" {
  type        = string
  description = "Public IPv4 address of the Kubernetes administrator as a /32."
  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && endswith(var.admin_cidr, "/32")
    error_message = "Enter your public IPv4 CIDR with a /32 suffix."
  }
}

variable "archive_bucket_name" {
  type        = string
  description = "Existing archive_bucket_name output from terraform/services."
}

variable "backend_iam_policy_arn" {
  type        = string
  description = "Existing backend_iam_policy_arn output from terraform/services."
}

variable "kubernetes_version" {
  type    = string
  default = "1.37"
}

variable "general_instance_type" {
  type    = string
  default = "t3.medium"
}

variable "app_instance_type" {
  type    = string
  default = "m6i.large"
}

variable "logan_image_digest" {
  type        = string
  default     = null
  description = "Immutable sha256 digest of the uploaded LogAn Lambda image."
  validation {
    condition     = var.logan_image_digest == null || can(regex("^sha256:[a-f0-9]{64}$", var.logan_image_digest))
    error_message = "Enter a sha256 image digest."
  }
}
