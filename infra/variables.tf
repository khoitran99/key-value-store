variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "ap-southeast-1"
}

variable "environment" {
  description = "Deployment environment (dev | prod)"
  type        = string
}

variable "cluster_size" {
  description = "Number of KV store nodes"
  type        = number
  default     = 5
}
