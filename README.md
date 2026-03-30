# Agentic Platform

A production-ready, multiservice AI agent platform. Natural language prompts from end users travel through a secure API gateway, into an AI orchestration layer, and out to external APIs — with full distributed tracing, metrics, and log aggregation exported to Grafana Cloud.

---

## Architecture Overview

```
Client
  │
  │  HTTPS + JWT
  ▼
┌─────────────┐     X-Internal-Secret     ┌──────────────────┐
│  API Facade │ ────────────────────────▶ │   Agent Brain    │
│  (Kotlin /  │                           │  (Python /       │
│  Micronaut) │                           │  LangGraph)      │
│  :8080      │                           │  :8001           │
└─────────────┘                           └────────┬─────────┘
                                                   │ MCP tool call
                                                   ▼
                                          ┌──────────────────┐
                                          │   MCP Server     │
                                          │  (Kotlin /       │
                                          │  Micronaut)      │
                                          │  :8002           │
                                          └────────┬─────────┘
                                                   │
                                                   ▼
                                          External API / SaaS

All three services ──OTLP──▶ OTel Collector ──▶ Grafana Cloud
                                                  (Tempo / Prometheus / Loki)
```

## Services

| Service                       | Language / Framework         | Port      | Responsibility                                                          |
|-------------------------------|------------------------------|-----------|-------------------------------------------------------------------------|
| [api-facade](./api-facade/)   | Kotlin / Micronaut           | 8080      | Public gateway — JWT auth, rate-limit, proxy to Agent Brain             |
| [agent-brain](./agent-brain/) | Python / FastAPI + LangGraph | 8001      | AI orchestration — routing, RAG, MCP calls, PII sanitisation            |
| [mcp-server](./mcp-server/)   | Kotlin / Micronaut           | 8002      | Tool executor — translates agent tool calls into external API requests  |
| otel-collector                | OpenTelemetry Contrib        | 4317/4318 | Telemetry aggregation — forwards traces, metrics, logs to Grafana Cloud |

## Prerequisites

| Tool                    | Version          |
|-------------------------|------------------|
| Docker & Docker Compose | ≥ 24             |
| JDK                     | 21               |
| Python                  | ≥ 3.11           |
| Gradle                  | Wrapper included |

## Quick Start (Local Development)

### 1. Environment files

Each service needs its own `.env`. Copy the examples and fill in the required values:

```bash
cp .env.example .env                         # OTel Collector — Grafana Cloud credentials
cp api-facade/.env.example api-facade/.env
cp agent-brain/.env.example agent-brain/.env
cp mcp-server/.env.example mcp-server/.env
```

Minimum required values across all `.env` files:

| Variable                | Where                                  | Description                            |
|-------------------------|----------------------------------------|----------------------------------------|
| `OPENAI_API_KEY`        | `agent-brain/.env`                     | OpenAI API key                         |
| `JWT_SECRET`            | `api-facade/.env`                      | ≥ 32-char secret for JWT signing       |
| `INTERNAL_SECRET`       | `api-facade/.env` + `agent-brain/.env` | Shared secret between Facade and Brain |
| `EXTERNAL_API_BASE_URL` | `mcp-server/.env`                      | Base URL of the target external API    |
| `EXTERNAL_API_KEY`      | `mcp-server/.env`                      | API key for the external API           |
| `GRAFANA_OTLP_ENDPOINT` | `.env`                                 | Grafana Cloud OTLP endpoint            |
| `GRAFANA_OTLP_AUTH`     | `.env`                                 | Grafana Cloud Basic auth (base64)      |

### 2. Start all services

```bash
docker compose up --build
```

Services start in dependency order: `otel-collector` → `agent-brain` → `api-facade` / `mcp-server`.

### 3. Send a prompt

```bash
# 1. Obtain a JWT (Micronaut security login endpoint)
TOKEN=$(curl -s -X POST http://localhost:8080/login \
  -H "Content-Type: application/json" \
  -d '{"username":"user","password":"password"}' | jq -r '.access_token')

# 2. Send a prompt
curl -X POST http://localhost:8080/api/v1/prompt \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the status of order 12345?"}'
```

## Request Flow

1. Client sends a JWT-authenticated `POST /api/v1/prompt` to the **API Facade**.
2. The Facade validates the JWT, extracts the subject as `sessionId`, and forwards the request to the **Agent Brain** with an `X-Internal-Secret` header and W3C `traceparent`.
3. The **Agent Brain** runs the LangGraph graph:
   - A GPT-4o **router** decides whether to call RAG, MCP, PII sanitiser, or the responder.
   - **RAG** queries a ChromaDB vector store for contextual knowledge.
   - **MCP** calls the MCP Server's `/mcp/tool/invoke` endpoint for real-time/external data.
   - **PII Sanitiser** scrubs names, emails, card numbers etc. from MCP responses before they reach the LLM context.
   - The **responder** generates the final answer.
4. The answer is returned up the chain to the client.
5. Every hop emits OTLP telemetry; the **OTel Collector** batches and exports to Grafana Cloud.

## Observability

| Signal | Destination | How to view |
|---|---|---|
| Traces | Grafana Cloud Tempo | Grafana → Explore → Tempo, search by `session_id` or `traceparent` |
| Metrics | Grafana Cloud Prometheus | Grafana → Dashboards, scrape via `/prometheus` on Facade & MCP Server |
| Logs | Grafana Cloud Loki | Grafana → Explore → Loki |

The OTel Collector automatically redacts `Authorization`, `X-Api-Key`, and `X-Internal-Secret` headers before export.

## Project Structure

```
agentic-platform/
├── docker-compose.yml            # Local dev orchestration
├── otel-collector-config.yaml    # OTel Collector pipeline config
├── .env.example                  # OTel Collector environment template
├── agent-brain/                  # Python AI orchestration service
├── api-facade/                   # Kotlin public API gateway
└── mcp-server/                   # Kotlin external-API tool executor
```

## Development

Each sub-project has its own README with service-specific setup, environment variables, and testing instructions:

- [agent-brain/README.md](./agent-brain/README.md)
- [api-facade/README.md](./api-facade/README.md)
- [mcp-server/README.md](./mcp-server/README.md)

## Production Deployment

> `docker-compose.yml` is for **local development only**.

For production, deploy each service independently to your container platform (Kubernetes, ECS, etc.) and configure the OTel Collector as a sidecar or DaemonSet. Ensure:

- `agent-brain` and `mcp-server` are on a private network, not reachable from the public internet.
- `INTERNAL_SECRET` is rotated regularly and stored in a secrets manager.
- ChromaDB is backed by persistent storage.
- JWT secrets meet your organisation's rotation policy.

