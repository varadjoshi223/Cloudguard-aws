# CloudGuard | AWS security and operations automation

[**Open the interactive dashboard ↗**](https://varadjoshi223.github.io/Cloudguard-aws/) · [Architecture](#architecture) · [Run locally](#run-locally)

CloudGuard monitors a Dockerized Flask store on EC2. It captures AWS configuration changes and application alarms, groups repeated events into incidents and emails the operator through SNS.

**Try the demo.** Open **Application errors**, then select **View related change**. A security group change preceded the error alarm by six minutes. Check the affected resource and actor before deciding whether it contributed to the failure. Filter by **CRITICAL** to inspect a separate public SSH example.

The GitHub Pages dashboard runs entirely in your browser with seven simulated incidents. The AWS deployment uses an IAM-authenticated API and a local viewer. The public page has no AWS credentials, live incident data or recovery controls.

## Architecture

![Build, event routing, investigation and controlled recovery in CloudGuard](docs/architecture.svg)

[Open the full-size diagram](docs/architecture.svg)

### Detection and investigation

| Signal | What the operator sees |
| --- | --- |
| Security group modified | Rule action, affected group and AWS identity. Newly authorized public SSH gets critical severity. |
| IAM policy modified | Policy activity forwarded from N. Virginia to Mumbai for review. |
| EC2 stop requested | Instance ID and caller. Check current instance state and planned maintenance. |
| S3 access configuration changed | Bucket and action. Verify effective access before declaring public exposure. |
| High CPU or repeated server errors | CloudWatch alarm for CPU averaging at least 80% or five HTTP 5xx responses in five minutes. |

- **Build.** GitHub Actions builds and tests the Flask container, scans it with Trivy and publishes the image to GHCR. EC2 pulls the image during bootstrap.
- **Collect.** CloudTrail archives management writes in S3. CloudWatch monitors EC2 and structured application logs. Five EventBridge rules route selected events in Mumbai.
- **Group.** The Python incident Lambda uses fixed ten-minute windows grouped by region, type, resource, actor and action. Event IDs help suppress retries. DynamoDB uses 1 RCU and 1 WCU with a seven-day incident expiry. SNS sends email on new groups.
- **Investigate.** The sandbox reader serves an IAM-signed GET /v1/incidents request. It flags a matching infrastructure change within 15 minutes before an application error alarm as a possible cause. Timing alone cannot establish causation.
- **Recover.** A separate SSM runbook checks for an application error incident and waits up to 15 minutes for approval. An approved run restarts the designated container and checks its health. This is a single-operator sandbox design.

## Run locally

For the interactive demo, open [docs/index.html](docs/index.html) locally in a browser or run the following from the repository root.

```bash
python3 -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Visit [localhost:8080](http://127.0.0.1:8080/). No AWS account is needed.

To test the store separately with Docker Compose v2, run the following and wait for the health check.

```bash
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:5000/health
curl -fsS http://127.0.0.1:5000/products
docker compose logs --tail 20
docker compose down
```

### Project files

| Directory | Contents |
| --- | --- |
| [application](application/) | Flask store, dependencies and Dockerfile |
| [.github/workflows](.github/workflows/) | CI, security scanning and image publishing |
| [cloudformation](cloudformation/) | AWS infrastructure templates |
| [engine](engine/) | Python incident processing |
| [docs](docs/) | Public interactive demo and architecture diagram |

### Verification and scope

The signed sandbox API returned HTTP 200 and 14 incident records during a manual test. The local viewer displayed those records. The static demo is independent of the sandbox. Live SSM rejection and approval tests are pending.

The diagram covers the AWS sandbox, including manual configuration steps. The repository alone does not provision the entire sandbox. Keep credentials and generated account-specific policies outside Git. AWS resources may incur charges.

**Varad Joshi** · [GitHub](https://github.com/varadjoshi223)
