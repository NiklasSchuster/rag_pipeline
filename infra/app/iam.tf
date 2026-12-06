# IAM roles for ECS. There are two, and the difference is a classic interview question:
#
# EXECUTION ROLE: used by ECS itself BEFORE your code starts. Pull the image from ECR, write
#                 logs, read the secret and inject it as an environment variable.
# TASK ROLE:      used by YOUR CODE while it runs. Our app reads the FAQ documents from S3, so
#                 it may list and read exactly that one bucket, nothing else.

# "Who may use these roles?" -> the ECS tasks service.
data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name               = "${var.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

# An AWS-managed policy with the standard permissions: ECR pull + CloudWatch logs.
resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Plus: read exactly one secret.
data "aws_iam_policy_document" "read_secret" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.llm_api_key.arn]
  }
}

resource "aws_iam_role_policy" "read_secret" {
  name   = "read-api-key"
  role   = aws_iam_role.execution.id
  policy = data.aws_iam_policy_document.read_secret.json
}

resource "aws_iam_role" "task" {
  name               = "${var.name}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

# The app (boto3 inside the container) gets these permissions automatically through the task role.
data "aws_iam_policy_document" "read_docs" {
  statement {
    actions   = ["s3:ListBucket"] # list the files: applies to the bucket itself
    resources = [aws_s3_bucket.docs.arn]
  }
  statement {
    actions   = ["s3:GetObject"] # read a file: applies to the objects, hence "/*"
    resources = ["${aws_s3_bucket.docs.arn}/*"]
  }
}

resource "aws_iam_role_policy" "read_docs" {
  name   = "read-docs"
  role   = aws_iam_role.task.id
  policy = data.aws_iam_policy_document.read_docs.json
}
