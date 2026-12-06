variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "name" {
  description = "Prefix for all resource names."
  type        = string
  default     = "faq-agent"
}

variable "image_tag" {
  description = "Which image tag in ECR to run. Empty = v<version from the .version file>, e.g. v0.1."
  type        = string
  default     = null
}

variable "desired_count" {
  description = "How many containers to run. 0 = stopped, costs only the load balancer."
  type        = number
  default     = 1
}

variable "allowed_cidr" {
  description = "Who can reach my backend."
  type        = string
  default     = "0.0.0.0/0"
}

variable "github_repository" {
  description = "GitHub repository (owner/name) that may push images to ECR."
  type        = string
  default     = "NiklasSchuster/rag_pipeline"
}
