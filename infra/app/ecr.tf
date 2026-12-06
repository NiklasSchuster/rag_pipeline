# ECR: a private Docker registry. You push the image here, ECS pulls it from here.

resource "aws_ecr_repository" "app" {
  name                 = var.name
  image_tag_mutability = "IMMUTABLE" # tag "v1" can't be overwritten: you always know what runs
  force_delete         = true        # allow destroy with images inside (learning setting)
}
