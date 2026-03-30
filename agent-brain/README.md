# Agent Brain

The AI orchestration layer of the Agentic Platform. Receives prompts from the API Facade, runs them through a [LangGraph](https://github.com/langchain-ai/langgraph) decision graph, and returns a final answer. All reasoning, tool calls, and PII sanitisation happen here.

---

## Responsibilities

- **LLM routing** — a GPT-4o router node decides at each step whether to query the knowledge base (RAG), call an external API (MCP), sanitise the response, or generate the final answer.
- **Retrieval-Augmented Generation (RAG)** — similarity search against a ChromaDB vector store to inject relevant context into the LLM.
- **MCP tool execution** — delegates real-time or user-specific data retrieval to the [MCP Server](../mcp-server/) via its `/mcp/tool/invoke` endpoint.
- **PII / PCI sanitisation** — after any MCP call, a dedicated GPT-4o-mini pass redacts names, emails, phone numbers, credit card numbers, SSNs, etc. before they appear in the final answer.
- **Distributed tracing** — propagates the W3C `traceparent` header from the API Facade through every outgoing call so all hops appear in a single Grafana Tempo trace.

## Tech Stack

| Component        | Technology                            |
|------------------|---------------------------------------|
| Web framework    | FastAPI                               |
| AI orchestration | LangGraph + LangChain                 |
| LLM provider     | OpenAI (GPT-4o / GPT-4o-mini)         |
| Vector store     | ChromaDB                              |
| Observability    | OpenTelemetry (OTLP gRPC) + LangSmith |
| Language         | Python ≥ 3.11                         |

## Agent Graph

```
START
  │
  ▼
router_node  ──── rag ──────▶ rag_node ──────────┐
  │                                               │
  ├─────────── mcp ──────▶ mcp_node ─────────────┤
  │                                               │
  ├─────── sanitize ──▶ sanitizer_node ───────────┤
  │                                               ▼
  └─────── respond ──────────────────▶ responder_node ──▶ END
```

Each pass through `router_node` is a live GPT-4o call. The cycle repeats until the router emits `respond`.

## Project Structure

```
agent-brain/
├── main.py                    # FastAPI app — /health and /invoke endpoints
├── config.py                  # Pydantic Settings — all config from environment
├── pyproject.toml             # Dependencies and tooling config
├── Dockerfile
├── .env.example               # Environment variable template
├── agent/
│   ├── graph.py               # LangGraph StateGraph definition
│   ├── state.py               # AgentState TypedDict (shared graph state)
│   └── tools/
│       ├── rag_tool.py        # ChromaDB similarity search
│       ├── mcp_tool.py        # HTTP client for the MCP Server
│       └── pii_sanitizer.py   # LLM-based PII / PCI redaction
└── observability/
    └── otel.py                # OpenTelemetry SDK setup and FastAPI instrumentation
```

## API

### `GET /health`

Returns service liveness. No authentication required.

**Response**
```json
{ "status": "ok", "service": "agent-brain" }
```

---

### `POST /invoke`

Runs a prompt through the LangGraph agent graph and returns the final answer.

> **Internal only.** Requires the `X-Internal-Secret` header. This endpoint must not be exposed to the public internet — only the API Facade should call it.

**Request headers**

| Header | Required | Description |
|---|---|---|
| `X-Internal-Secret` | ✅ | Shared secret configured via `EXPECTED_INTERNAL_SECRET` env var |
| `traceparent` | Recommended | W3C trace context propagated from the Facade |

**Request body**
```json
{
  "prompt": "What is the status of order 12345?",
  "session_id": "optional-uuid-for-correlation"
}
```

**Response body**
```json
{
  "answer": "Order 12345 is currently being processed...",
  "session_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

## Environment Variables

Copy `.env.example` to `.env` and fill in the required values.

| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | ✅ | — | OpenAI API key |
| `EXPECTED_INTERNAL_SECRET` | ✅ | `change-me` | Must match `INTERNAL_SECRET` in api-facade |
| `MCP_SERVER_URL` | ✅ | `http://localhost:8002` | Base URL of the MCP Server |
| `CHROMA_HOST` | ✅ | `localhost` | ChromaDB host |
| `CHROMA_PORT` | | `8000` | ChromaDB port |
| `CHROMA_COLLECTION_NAME` | | `knowledge_base` | ChromaDB collection |
| `LANGCHAIN_API_KEY` | Recommended | — | LangSmith API key for trace logging |
| `LANGCHAIN_PROJECT` | | `agent-brain` | LangSmith project name |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | | `http://localhost:4317` | OTel Collector OTLP gRPC endpoint |
| `APP_ENV` | | `development` | Set to `production` to disable Swagger UI |
| `APP_PORT` | | `8001` | Listening port |

## Local Development

### With Docker Compose (recommended)

Run from the repo root:

```bash
docker compose up --build agent-brain
```

### Standalone

```bash
cd agent-brain

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"

# Start ChromaDB (required for RAG)
docker run -p 8000:8000 chromadb/chroma

# Copy and configure environment
cp .env.example .env
# Edit .env — set OPENAI_API_KEY, EXPECTED_INTERNAL_SECRET, etc.

# Run the service
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
```

Swagger UI is available at [http://localhost:8001/docs](http://localhost:8001/docs) when `APP_ENV=development`.

## Testing

```bash
pip install -e ".[dev]"
pytest
```

## Observability

- **Traces** — emitted via OTLP gRPC to the OTel Collector. Each `rag_lookup`, `mcp_call`, and `pii_sanitizer` step creates a child span under the parent `POST /invoke` span.
- **LangSmith** — when `LANGCHAIN_API_KEY` is set, every LangGraph run is logged to LangSmith for prompt-level debugging.
- **Logs** — structured JSON logs on stdout; forwarded to Grafana Loki via the OTel Collector.

