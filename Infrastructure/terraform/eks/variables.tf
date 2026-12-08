
variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "admin_cidr" {
  type        = string
  description = "Your public IPv4 address with /32"
}

variable "archive_bucket_name" {
  type        = string
  description = "Bucket created by the separate terraform/archive configuration"
}

variable "kubernetes_version" {
  type        = string
  description = "EKS version in standard support in the selected region"
  default     = "1.37"
}
