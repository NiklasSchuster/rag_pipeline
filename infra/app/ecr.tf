# ECR: a private Docker registry. You push the image here, ECS pulls it from here.

resource "aws_ecr_repository" "app" {
  name                 = var.name
  image_tag_mutability = "IMMUTABLE" # tag "v1" can't be overwritten: you always know what runs
  force_delete         = true        # allow destroy with images inside (learning setting)
}

# Lifecycle policy: ECR deletes old images automatically (checked about once a day).
# Rules are evaluated by priority, lowest first. Careful in production: rule 2 also deletes the
# image that is currently running if it is older than 30 days. A common alternative is
# "keep the newest N images" (countType = "imageCountMoreThan").
resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Delete untagged images after 1 day"
        selection = {
          tagStatus   = "untagged"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = 1
        }
        action = { type = "expire" }
      },
      {
        rulePriority = 2
        description  = "Delete all images older than 30 days"
        selection = {
          tagStatus   = "any"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = 30
        }
        action = { type = "expire" }
      },
    ]
  })
}
