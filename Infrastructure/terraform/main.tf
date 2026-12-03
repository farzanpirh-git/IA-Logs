
terraform {
  required_version = ">= 1.5.7"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# Networking: public-only lab, no NAT Gateway
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 6.0"

  name = "eks-test-vpc"
  cidr = "10.20.0.0/16"

  azs = [
    "${var.aws_region}a",
    "${var.aws_region}b"
  ]

  public_subnets = [
    "10.20.1.0/24",
    "10.20.2.0/24"
  ]

  map_public_ip_on_launch = true

  enable_nat_gateway = false
  create_igw         = true

  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Environment = "test"
    Project     = "ia-logs"
  }
}
