# EKS cluster with one small EC2 worker
module "eks" {
  source             = "terraform-aws-modules/eks/aws"
  version            = "~> 21.0"
  kubernetes_version = var.kubernetes_version
  name               = "eks-log-test"
  enable_irsa        = true

  # Minimal-cost disposable EKS lab
  create_kms_key              = false
  encryption_config           = null
  attach_encryption_policy    = false
  create_cloudwatch_log_group = false
  enabled_log_types           = []

  endpoint_public_access  = true
  endpoint_private_access = true

  endpoint_public_access_cidrs = [
    var.admin_cidr
  ]

  enable_cluster_creator_admin_permissions = true

  vpc_id     = module.vpc.vpc_id
  subnet_ids = module.vpc.public_subnets

  addons = {
    coredns    = {}
    kube-proxy = {}
    vpc-cni = {
      before_compute = true
    }
  }

  eks_managed_node_groups = {
    test = {
      instance_types = ["t3.small"]
      capacity_type  = "ON_DEMAND"

      min_size     = 1
      max_size     = 1
      desired_size = 1

      disk_size = 20

      # Only one worker in one subnet
      subnet_ids = [
        module.vpc.public_subnets[0]
      ]
    }
  }

  tags = {
    Environment = "test"
    Project     = "ia-logs"
  }
}

