# CloudGuard | AWS security and operations automation

[**Open the interactive dashboard ↗**](https://varadjoshi223.github.io/Cloudguard-aws/) · [Architecture](#architecture) · [Run locally](#run-locally)

CloudGuard monitors a Dockerized Flask store on EC2. It captures AWS configuration changes and application alarms, groups repeated events into incidents and emails the operator through SNS.

**Try the demo.** Open **Application errors**, then select **View related change**. A security group change preceded the error alarm by six minutes. Check the affected resource and actor before deciding whether it contributed to the failure. Filter by **CRITICAL** to inspect a separate public SSH example.

The GitHub Pages dashboard runs entirely in your browser with seven simulated incidents. The AWS deployment uses an IAM-authenticated API and a local viewer. The public page has no AWS credentials, live incident data or recovery controls.

## Architecture

CloudGuard runs in **Mumbai (ap-south-1)**. A second EventBridge rule in **N. Virginia (us-east-1)** forwards IAM policy changes to Mumbai. The arrows below show how events and dashboard requests reach the same incident table.

```mermaid
flowchart LR
    subgraph sources["Monitoring and audit"]
        CW["CloudWatch<br/>EC2 CPU and HTTP 5xx"]
        CT["CloudTrail<br/>EC2 and S3 changes"]
        VA["EventBridge<br/>N. Virginia"]
    end

    subgraph pipeline["Incident processing · Mumbai"]
        EB["EventBridge<br/>5 rules"]
        FN["Incident Lambda<br/>Classify and group"]
        EB -->|Matched event| FN
    end

    subgraph records["Storage and alerts"]
        LOGS[("S3<br/>Audit logs")]
        DB[("DynamoDB<br/>Incidents")]
        MAIL["SNS<br/>Email alerts"]
    end

    subgraph readpath["Private dashboard · Read only"]
        UI["Local viewer"]
        API["API Gateway<br/>GET /v1/incidents"]
        READ["Reader Lambda<br/>Correlate changes"]
        UI -->|Signed request| API
        API -->|Invoke| READ
    end

    CW -->|Alarm| EB
    CT -->|API activity| EB
    VA -->|IAM writes| EB
    CT -->|Archive| LOGS
    FN -->|Create or update| DB
    FN -->|New incident| MAIL
    READ -->|Read records| DB
```

[View the full architecture, including CI and recovery](docs/architecture.svg)

### Fingerprinting and noise reduction

The processor groups events by **region, incident type, resource, actor, action and ten-minute window**. It uses the event ID to distinguish a delivery retry from a new occurrence.

| Incoming event | Incident record | Email |
| --- | --- | --- |
| First event in a group | Create a record with count 1 | Publish to SNS |
| Same event delivered again after notification | Leave the count unchanged | Skip |
| Different event in the same group | Increment the count | Skip |
| Same activity in a new time window | Create another incident | Publish to SNS |

The reader checks the 15 minutes before an application error alarm for changes to the store’s security group or a stop request for its EC2 instance. It highlights the closest match as a **possible cause**. Confirm the relationship using CloudTrail and application logs.

### Approval-based recovery

An operator starts the runbook from the CLI after reviewing an incident. Only an approved request can reach the restart step.

```mermaid
flowchart LR
    subgraph request["Operator"]
        CLI["Submit incident ID"]
    end
    subgraph approval["Systems Manager Automation"]
        CHECK{"Application error<br/>in DynamoDB?"}
        GATE{"Approved within<br/>15 minutes?"}
        STOP["Stop without restart"]
        CHECK -->|Yes| GATE
        CHECK -->|No| STOP
        GATE -->|Reject or timeout| STOP
    end
    subgraph command["Run Command on EC2"]
        RESTART["Restart cloudguard-app"]
        HEALTH["Check /health"]
        RESTART --> HEALTH
    end
    CLI --> CHECK
    GATE -->|Approve| RESTART
```

## What CloudGuard detects

| Signal | What the operator sees |
| --- | --- |
| Security group modified | Rule action, affected group and AWS identity. Newly authorized public SSH gets critical severity. |
| IAM policy modified | Policy activity forwarded from N. Virginia to Mumbai for review. |
| EC2 stop requested | Instance ID and caller. Check current instance state and planned maintenance. |
| S3 access configuration changed | Bucket and action. Verify effective access before declaring public exposure. |
| High CPU or repeated server errors | CloudWatch alarm for CPU averaging at least 80% or five HTTP 5xx responses in five minutes. |

- **Build.** GitHub Actions builds and tests the Flask container, scans it with Trivy and publishes the image to GHCR. EC2 pulls the image during bootstrap.
- **Collect.** CloudTrail archives management writes in S3. CloudWatch monitors EC2 and structured application logs. Five EventBridge rules route selected events in Mumbai.
- **Store.** The incident table uses one provisioned read capacity unit and one write capacity unit. Incidents expire after seven days.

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
