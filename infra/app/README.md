# Deploy the FAQ agent to AWS

The FAQ agent runs as a Docker container on
**ECS Fargate** behind a **load balancer**, with the API key in **Secrets Manager**, the FAQ documents in **S3** and logs in
**CloudWatch**.

```
internet ──▶ ALB (port 80) ──▶ ECS service (Fargate, 1 container, port 8000) ──▶ Mistral API
                                    │  image from ECR
                                    │  API key from Secrets Manager
                                    │  FAQ documents from S3 (read at start-up)
                                    └─ logs to CloudWatch
```

## The files

| File | Creates | Terraform concept used |
|---|---|---|
| `versions.tf` | provider, default tags | `default_tags` |
| `variables.tf` / `outputs.tf` | inputs, printed values | variables, outputs |
| `network.tf` | 2 security groups (reads the default VPC) | data sources, `for_each` |
| `ecr.tf` | Docker registry | |
| `secrets.tf` | empty secret for the API key | |
| `github_oidc.tf` | OIDC provider and a role that lets GitHub Actions push to ECR | trust policy with conditions |
| `s3.tf` | private bucket for the FAQ documents, uploads `src/faq_agent/docs/*.md` | `for_each` over `fileset()` |
| `iam.tf` | execution role and task role (the task role may read the docs bucket) | references between resources |
| `alb.tf` | load balancer, target group, listener | |
| `ecs.tf` | log group, cluster, task definition, service | `jsonencode` |
| `tests/app.tftest.hcl` | nothing (mocked) | `terraform test`, `mock_provider` |

Everything is in one folder on purpose: it's easier to read. Once you're comfortable, try moving the
ECS parts into a module.

## Costs

About **$0.06 per hour** (about $1.50 per day) while running: the load balancer, one small Fargate task, and the public IP addresses.
`terraform destroy` stops all costs. `terraform test` and `terraform plan` are free.

## Step by step

**0. Test without AWS:**

```powershell
cd D:\git_workspaces\rag_pipeline\infra\app
terraform init
terraform test           # "2 passed"
```

**1. Create the infrastructure without containers.** The image doesn't exist yet, so start with 0:

```powershell
terraform apply -var desired_count=0
```

**2. Put your API key in the secret:**

```powershell
aws secretsmanager put-secret-value --secret-id faq-agent/mistral-api-key --secret-string "YOUR_MISTRAL_KEY"
```

**3. Build and push the image** (Docker Desktop must be running):

```powershell
$ECR = terraform output -raw ecr_repository_url
aws ecr get-login-password --region eu-central-1 | docker login --username AWS --password-stdin $ECR.Split("/")[0]
cd ..\..
docker build -t "${ECR}:v1" .
docker push "${ECR}:v1"
cd infra\app
```

**4. Start one container:**

```powershell
terraform apply          # desired_count is back to its default of 1
```

After 2 to 3 minutes, open the `url` output plus `/docs` in your browser and try `POST /chat`.
In the AWS console look at: ECS > Clusters > faq-agent (the running task), EC2 > Load Balancers >
Target groups (health checks), CloudWatch > Log groups > `/ecs/faq-agent` (the app's output).

**5. Deploy a new version:** change some code, then

```powershell
docker build -t "${ECR}:v2" ..\..
docker push "${ECR}:v2"
terraform apply -var image_tag=v2
```

Terraform registers a new task definition revision, and ECS replaces the container. Watch it in the
ECS console under Deployments.

**6. Clean up:**

```powershell
terraform destroy
```

## Deploy an image from GitHub (optional)

CI pushes every `master` build to `ghcr.io/niklasschuster/rag_pipeline`. The manual workflow
**Copy image from GHCR to ECR** (Actions tab > Run workflow) copies one of those images to ECR under a
new tag. GitHub logs in to AWS with OIDC (`github_oidc.tf`), so no AWS keys are stored in GitHub.

One-time setup: after `terraform apply`, add the output `github_actions_role_arn` as the repository
variable `AWS_ROLE_ARN` (GitHub repo > Settings > Secrets and variables > Actions > Variables).
The version comes from the `.version` file in the project root: `version="0.1"` becomes the image tag
`v0.1`. To release, bump `.version`, push, wait for CI, run the workflow (leave `target_tag` empty),
then `terraform apply`. Terraform reads the same file, so no `-var image_tag` is needed. ECR tags are
immutable, so the workflow stops if that version already exists.

The manual workflow **Deploy to ECS** then puts that tag live without Terraform: it registers a new
task definition revision with the new image, updates the service, and fails if ECS rolled back.
Terraform ignores which task definition the service runs (`ignore_changes` in `ecs.tf`), so a later
`terraform apply` never undoes a deployment: Terraform owns the infrastructure, the workflow owns
the deployments. If the repository secret `MISTRAL_API_KEY` is set in GitHub, the workflow also writes
it to Secrets Manager, so step 2 above isn't needed after a fresh `terraform apply`.

## Updating the FAQ documents

Edit a file in `src/faq_agent/docs/`, then `terraform apply`. Terraform sees the changed MD5 hash
(`etag`) and re-uploads only that file. The app reads the documents at start-up, so restart it:

```bash
aws ecs update-service --cluster faq-agent --service faq-agent --force-new-deployment
```

## Why each step is in that order

- ECS can't start a container from an image that hasn't been pushed, so step 1 uses 0 containers.
- The container can't start while the secret is empty (ECS fails to inject it), so step 2 comes
  before step 4.
