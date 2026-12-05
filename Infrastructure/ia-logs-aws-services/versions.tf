terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws     = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags      = {
      Project   = "ia-logs"
      ManagedBy = "Terraform"
      Stage     = "milestone-4"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition

  archive_bucket_name = coalesce(var.archive_bucket_name, "${var.name_prefix}-archive-${local.account_id}-${var.aws_region}")
  raw_prefix          = "raw/logsynth/"
  processed_prefix    = "processed/logan/"

  raw_rule_id       = "expire-raw-logs"
  processed_rule_id = "expire-logan-parquet"
}
