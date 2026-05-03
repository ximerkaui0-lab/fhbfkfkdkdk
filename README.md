# SentinelFlow

**SOC Alert Triage Automation Framework**

SentinelFlow reduces security alert triage time from 45 minutes to under 5 minutes per incident by integrating Splunk Enterprise Security, CrowdStrike Falcon, and the MITRE ATT&CK framework with ML-based classification.

## Architecture

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────────┐
│ Splunk ES    │────▶│  SentinelFlow    │────▶│  ServiceNow     │
│ REST API     │     │  Pipeline        │     │  Security Ops   │
└─────────────┘     │                  │     └─────────────────┘
                     │  1. Ingest       │
┌─────────────┐     │  2. Enrich       │     ┌─────────────────┐
│ CrowdStrike  │────▶│  3. Correlate    │────▶│  Audit Logs     │
│ Falcon API   │     │  4. Classify     │     │  (JSON)         │
└─────────────┘     │  5. Report       │     └─────────────────┘
                     │                  │
┌─────────────┐     │  ML Engine:      │
│ MITRE ATT&CK │────▶│  TF-IDF + RF    │
│ Framework    │     └──────────────────┘
└─────────────┘
```

## Features

- **Splunk ES Integration** — OAuth2-authenticated REST API client for notable event ingestion
- **CrowdStrike Falcon Enrichment** — Host context lookup via `/devices/queries/devices/v1`
- **MITRE ATT&CK Cross-Reference** — TTP extraction and keyword-based technique matching
- **ML Classification** — TF-IDF vectorisation + RandomForestClassifier for severity assignment (P1–P5)
- **ServiceNow Reports** — Structured JSON incident reports with recommended actions
- **Async Pipeline** — `aiohttp` connection pool with configurable concurrency
- **Resilience** — Exponential backoff retries + circuit breaker via `tenacity`
- **Audit Logging** — Structured JSON logs for SOC 2 Type II / PCI-DSS 4.0 compliance

## Quick Start

### Prerequisites

- Python 3.11+
- API credentials for Splunk ES, CrowdStrike Falcon, and ServiceNow

### Installation

```bash
pip install -e ".[dev]"
```

### Configuration

Copy and edit the configuration file:

```bash
cp config.yaml config.local.yaml
# Edit config.local.yaml with your API endpoints and credentials
```

Set environment variables for secrets:

```bash
export SPLUNK_TOKEN="your-splunk-bearer-token"
export CROWDSTRIKE_CLIENT_ID="your-client-id"
export CROWDSTRIKE_CLIENT_SECRET="your-client-secret"
export SERVICENOW_USER="your-username"
export SERVICENOW_PASSWORD="your-password"
```

### Running Tests

```bash
pytest --cov=sentinelflow --cov-report=term-missing -v
```

### Linting

```bash
ruff check sentinelflow/ tests/
ruff format --check sentinelflow/ tests/
```

## Docker

```bash
# Run the pipeline
docker compose up sentinelflow

# Run tests
docker compose --profile testing up tests
```

## Project Structure

```
sentinelflow/
├── sentinelflow/
│   ├── __init__.py           # Package init
│   ├── config.py             # YAML config loading + Pydantic models
│   ├── models.py             # Domain models (alerts, hosts, incidents)
│   ├── splunk_client.py      # Splunk ES REST API client
│   ├── crowdstrike_client.py # CrowdStrike Falcon API client
│   ├── mitre_attack.py       # MITRE ATT&CK TTP lookup
│   ├── classifier.py         # ML classification engine
│   ├── servicenow.py         # ServiceNow incident report generator
│   ├── pipeline.py           # Alert triage orchestration pipeline
│   ├── resilience.py         # Circuit breaker + retry patterns
│   └── logging_config.py     # Structured JSON audit logging
├── tests/                    # pytest test suite with mock fixtures
├── docs/                     # Sphinx documentation
├── config.yaml               # Default configuration template
├── docker-compose.yml        # Containerised deployment
├── Dockerfile
└── pyproject.toml
```

## Severity Levels

| Level | Label         | Response SLA    |
|-------|---------------|-----------------|
| P1    | Critical      | Immediate       |
| P2    | High          | 15 minutes      |
| P3    | Medium        | 1 hour          |
| P4    | Low           | 4 hours         |
| P5    | Informational | Trend analysis  |

## Compliance

All classification decisions are logged to a dedicated audit trail in structured JSON format, supporting SOC 2 Type II evidence collection and PCI-DSS 4.0 requirement 10.2 (audit logging).

## License

MIT
