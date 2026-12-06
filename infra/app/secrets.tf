# The Mistral API key lives in Secrets Manager. Terraform only creates the empty "box".
# You put the key in with the AWS CLI (see README), so it never appears in code or state.

resource "aws_secretsmanager_secret" "llm_api_key" {
  name                    = "${var.name}/mistral-api-key"
  recovery_window_in_days = 0 # delete immediately on destroy (learning setting)
}
