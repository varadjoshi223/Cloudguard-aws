# CloudGuard

### Intelligent AWS Security and Operations Automation Platform

CloudGuard is an event-driven cloud monitoring and incident
response platform designed to detect, investigate and manage
AWS infrastructure and application incidents.

## Problem Statement

Cloud infrastructure faces operational failures and security
misconfigurations that require continuous monitoring and
timely investigation.

CloudGuard aims to centralize incident detection, notification,
investigation and controlled remediation.

## Target Use Cases

- Security group modification detection
- Suspicious IAM policy changes
- Unexpected EC2 instance shutdown
- S3 public access configuration changes
- High CPU utilization
- Repeated application failures

## Technology Stack

- Python and Flask
- Docker and Docker Compose
- Git and GitHub
- GitHub Actions
- AWS CloudFormation
- Amazon EC2, VPC, IAM and S3
- Amazon CloudWatch
- AWS CloudTrail
- Amazon EventBridge
- AWS Lambda
- Amazon DynamoDB
- Amazon SNS
- Amazon API Gateway
- AWS Systems Manager

## Development Progress

- [x] Dockerized Flask application
- [x] Container health checks
- [x] Structured JSON logging
- [x] Controlled failure simulation
- [x] Docker Compose configuration
- [ ] CI/CD pipeline
- [ ] AWS infrastructure provisioning
- [ ] Security and operational monitoring
- [ ] Incident detection and correlation
- [ ] Dashboard and remediation

## Local Deployment

Start the application:

```bash
docker compose up -d --build
```

Check container status:

```bash
docker compose ps
```

Check application health:

```bash
curl http://localhost:5000/health
```

View application logs:

```bash
docker compose logs -f
```

Stop and remove containers:

```bash
docker compose down
```

## Application Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| / | GET | Homepage |
| /health | GET | Health check |
| /products | GET | Product catalogue |
| /order/1 | POST | Simulated order |
| /simulate/error | POST | Application failure |
| /simulate/cpu | POST | CPU load simulation |

## Project Status

Under active development.

## Author

Varad Joshi