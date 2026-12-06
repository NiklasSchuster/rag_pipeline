output "url" {
  description = "Open <url>/docs in the browser."
  value       = "http://${aws_lb.app.dns_name}"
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
