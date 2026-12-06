# The image tag comes from the .version file in the project root (e.g. version="0.1" -> "v0.1"),
# unless -var image_tag=... is given. The "Copy image from GHCR to ECR" workflow uses the same rule.
locals {
  version   = regex("[0-9]+(?:\\.[0-9]+)*", file("${path.module}/../../.version"))
  image_tag = coalesce(var.image_tag, "v${local.version}")
}

# ECS Fargate: runs the container without servers to manage.
#   cluster         = a group of services
#   task definition = the recipe: image, CPU, memory, env vars, secrets, logging
#   service         = keeps N copies of the task running and connected to the load balancer

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.name}"
  retention_in_days = 14
}

resource "aws_ecs_cluster" "main" {
  name = var.name
}

resource "aws_ecs_task_definition" "app" {
  family                   = var.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc" # each task gets its own network interface and IP
  cpu                      = 256      # 0.25 vCPU
  memory                   = 512      # MiB
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  container_definitions = jsonencode([{
    name         = "app"
    image        = "${aws_ecr_repository.app.repository_url}:${local.image_tag}"
    essential    = true
    portMappings = [{ containerPort = 8000 }]

    environment = [
      { name = "FAQ_MODEL", value = "mistral-small-latest" },
      { name = "FAQ_DOCS_BUCKET", value = aws_s3_bucket.docs.id }, # load the docs from S3
    ]
    # ECS reads the secret at start-up and sets it as an environment variable.
    secrets = [
      { name = "MISTRAL_API_KEY", valueFrom = aws_secretsmanager_secret.llm_api_key.arn },
    ]

    # Everything the app prints goes to CloudWatch Logs.
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "app"
      }
    }
  }])
}

resource "aws_ecs_service" "app" {
  name            = var.name
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.app.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = data.aws_subnets.default.ids
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = true # needed to reach the internet from the default VPC without NAT
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "app"
    container_port   = 8000
  }

  # If a new version keeps failing health checks, roll back to the previous one.
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  # Deployments (which image runs) are done by the "Deploy to ECS" GitHub workflow, not by
  # Terraform. Without this, every terraform apply would switch the service back to the task
  # definition below. Terraform still creates the service and the first task definition.
  lifecycle {
    ignore_changes = [task_definition]
  }

  depends_on = [aws_lb_listener.http]
}
