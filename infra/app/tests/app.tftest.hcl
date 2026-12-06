# `terraform test` with a MOCKED AWS provider: runs the whole configuration without an AWS
# account. Some arguments are checked to look like real ARNs, so we give the mock realistic values.

mock_provider "aws" {
  mock_data "aws_subnets" {
    defaults = { ids = ["subnet-aaa", "subnet-bbb"] }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_secretsmanager_secret" {
    defaults = { arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:mock" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::faq-agent-docs-mock", id = "faq-agent-docs-mock" }
  }
  mock_resource "aws_ecs_cluster" {
    defaults = { arn = "arn:aws:ecs:eu-central-1:123456789012:cluster/mock" }
  }
  mock_resource "aws_ecs_task_definition" {
    defaults = { arn = "arn:aws:ecs:eu-central-1:123456789012:task-definition/mock:1" }
  }
  mock_resource "aws_lb" {
    defaults = {
      arn      = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:loadbalancer/app/mock/1"
      dns_name = "mock.eu-central-1.elb.amazonaws.com"
    }
  }
  mock_resource "aws_lb_target_group" {
    defaults = { arn = "arn:aws:elasticloadbalancing:eu-central-1:123456789012:targetgroup/mock/1" }
  }
  mock_resource "aws_ecr_repository" {
    defaults = { repository_url = "123456789012.dkr.ecr.eu-central-1.amazonaws.com/faq-agent" }
  }
}

run "deploys_with_defaults" {
  command = apply

  assert {
    condition     = output.url == "http://mock.eu-central-1.elb.amazonaws.com"
    error_message = "url should come from the load balancer's DNS name."
  }

  assert {
    condition     = length(aws_s3_object.docs) == 3
    error_message = "All three FAQ documents should be uploaded to S3."
  }

  assert {
    condition     = contains([for e in jsondecode(aws_ecs_task_definition.app.container_definitions)[0].environment : e.name], "FAQ_DOCS_BUCKET")
    error_message = "The container should be told which bucket to read the docs from."
  }

  assert {
    condition     = aws_ecs_service.app.desired_count == 1
    error_message = "One container by default."
  }

  assert {
    condition     = jsondecode(aws_ecs_task_definition.app.container_definitions)[0].image == "123456789012.dkr.ecr.eu-central-1.amazonaws.com/faq-agent:${output.image_tag}"
    error_message = "The task should run the image tag from .version from our ECR repository."
  }

  assert {
    condition     = can(regex("^v[0-9]+(\\.[0-9]+)*$", output.image_tag))
    error_message = "The default image tag should be v<version from .version>, e.g. v0.1."
  }
}

run "can_be_scaled_to_zero" {
  command = plan

  variables {
    desired_count = 0
  }

  assert {
    condition     = aws_ecs_service.app.desired_count == 0
    error_message = "desired_count = 0 should stop all containers."
  }
}

run "image_tag_can_be_overridden" {
  command = plan

  variables {
    image_tag = "v9"
  }

  assert {
    condition     = output.image_tag == "v9"
    error_message = "-var image_tag should win over the .version file."
  }
}
