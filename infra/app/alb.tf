# Application Load Balancer: the public URL. It forwards requests to healthy containers.
#   load balancer -> listener (port 80) -> target group -> container IPs

resource "aws_lb" "app" {
  name               = var.name
  load_balancer_type = "application"
  subnets            = data.aws_subnets.default.ids
  security_groups    = [aws_security_group.alb.id]
  idle_timeout       = 120 # LLM answers can take a while
}

resource "aws_lb_target_group" "app" {
  name        = var.name
  port        = 8000
  protocol    = "HTTP"
  vpc_id      = data.aws_vpc.default.id
  target_type = "ip" # Fargate containers are registered by IP address

  # On a deployment, the old container keeps getting no new requests but may finish running ones
  # for this long before it is stopped. The default is 300 s, which makes every deploy ~5 min slower.
  deregistration_delay = 30

  health_check {
    path = "/health" # the endpoint in api.py. Unhealthy containers get no traffic.
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.app.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}
