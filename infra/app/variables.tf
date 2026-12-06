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
  description = "Which image tag in ECR to run."
  type        = string
  default     = "v1"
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
