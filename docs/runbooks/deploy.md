# Deployment runbook

## Milestone 0 status

There is no deployable NomadGrid application or production infrastructure yet. Do not interpret the existence of Docker Compose as a production deployment mechanism.

The approved long-term direction is containerized workloads on managed AWS services (ECS Fargate, RDS PostgreSQL/PostGIS, ElastiCache-compatible ephemeral coordination, S3/CloudFront, managed secrets/logging) provisioned through Terraform when the production-infrastructure milestone is approved.

This runbook becomes executable only when staging/production infrastructure exists.
