output "url" {
  description = "Open <url>/docs in the browser."
  value       = "http://${aws_lb.app.dns_name}"
}

output "image_tag" {
  description = "The image tag ECS runs."
  value       = local.image_tag
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "secret_name" {
  value = aws_secretsmanager_secret.llm_api_key.name
}

output "log_group" {
  value = aws_cloudwatch_log_group.app.name
}

output "docs_bucket" {
  value = aws_s3_bucket.docs.id
}

output "github_actions_role_arn" {
  description = "Set this as the repository variable AWS_ROLE_ARN in GitHub."
  value       = aws_iam_role.github_actions.arn
}
