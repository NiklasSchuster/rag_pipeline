# The FAQ documents live in an S3 bucket. The app reads them at start-up (env var FAQ_DOCS_BUCKET).
#
# Who can read this bucket? Not decided by security groups (S3 isn't inside the VPC), only by IAM:
# you (admin in this account) and the ECS task role (see iam.tf). Public access is blocked.

resource "aws_s3_bucket" "docs" {
  bucket_prefix = "${var.name}-docs-" # AWS adds a unique suffix
  force_destroy = true                # let `terraform destroy` delete it with the files inside
}

resource "aws_s3_bucket_public_access_block" "docs" {
  bucket                  = aws_s3_bucket.docs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

locals {
  docs_dir = "${path.module}/../../src/faq_agent/docs"
}

# Upload every .md file from the repo: one S3 object per file (for_each over a set of file names).
# etag = the file's MD5 hash, so `terraform apply` re-uploads a file when its content changes.
resource "aws_s3_object" "docs" {
  for_each     = fileset(local.docs_dir, "*.md")
  bucket       = aws_s3_bucket.docs.id
  key          = "docs/${each.value}"
  source       = "${local.docs_dir}/${each.value}"
  etag         = filemd5("${local.docs_dir}/${each.value}")
  content_type = "text/markdown"
}
