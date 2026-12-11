locals {
  worker_defaults = {
    ami_type      = "AL2023_x86_64_STANDARD"
    capacity_type = "ON_DEMAND"
    min_size      = 1
    max_size      = 1
    desired_size  = 1
    block_device_mappings = {
      root = {
        device_name = "/dev/xvda"
        ebs = {
          volume_type           = "gp3"
          volume_size           = 20
          encrypted             = true
          delete_on_termination = true
        }
      }
    }
  }
}

module "eks" {
  source             = "terraform-aws-modules/eks/aws"
  version            = "21.30.2"
  kubernetes_version = var.kubernetes_version
  name               = "eks-log-test"
  enable_irsa        = true

  upgrade_policy = { support_type = "STANDARD" }

  create_kms_key              = false
  encryption_config           = null
  attach_encryption_policy    = false
  create_cloudwatch_log_group = false
  enabled_log_types           = []

  endpoint_public_access                   = true
  endpoint_private_access                  = true
  endpoint_public_access_cidrs             = [var.admin_cidr]
  enable_cluster_creator_admin_permissions = true

  vpc_id     = module.vpc.vpc_id
  subnet_ids = module.vpc.public_subnets

  addons = {
    coredns                = {}
    kube-proxy             = {}
    vpc-cni                = { before_compute = true }
    eks-pod-identity-agent = { before_compute = true }
    aws-ebs-csi-driver = {
      pod_identity_association = [{
        role_arn = terraform_data.ebs_role_ready.output
        service_account = "ebs-csi-controller-sa"
      }]
    }
  }

  eks_managed_node_groups = {
    general = merge(local.worker_defaults, {
      instance_types = [var.general_instance_type]
      subnet_ids     = [module.vpc.public_subnets[0]]
      labels         = { "ia-logs-role" = "general" }
    })
    apps = merge(local.worker_defaults, {
      instance_types = [var.app_instance_type]
      subnet_ids     = [module.vpc.public_subnets[0]]
      labels         = { "ia-logs-role" = "apps" }
    })
  }


  tags = {
    Environment = "test"
    Project     = "ia-logs"
  }
}

resource "terraform_data" "ebs_role_ready" {
  input      = aws_iam_role.ebs.arn
  depends_on = [aws_iam_role_policy_attachment.ebs]
}
