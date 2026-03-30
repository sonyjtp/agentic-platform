# MCP Server

The internal tool-execution layer of the Agentic Platform. Receives structured tool-invocation requests from the [Agent Brain](../agent-brain/), translates them into calls against a configured external API, and returns the raw results. It is not reachable from the public internet.

---

## Responsibilities

- **Tool routing** — maps logical tool names (e.g. `get_resource`) to concrete HTTP calls on the external API. New tools are added by extending the `McpToolService` routing table and adding methods to `ExternalApiClient`.
- **External API integration** — a Micronaut declarative HTTP client handles connection pooling, timeouts, and serialisation for the external API.
- **Distributed tracing** — Micronaut's OTel instrumentation automatically extracts the incoming W3C `traceparent` header from the Agent Brain and injects it into every outgoing external API call, extending the end-to-end Grafana Tempo trace.
- **Metrics** — exposes a Prometheus-compatible `/prometheus` scrape endpoint via Micrometer.

## Tech Stack

| Component     | Technology                        |
|---------------|-----------------------------------|
| Framework     | Micronaut 4                       |
| Language      | Kotlin / JVM 21                   |
| HTTP client   | Micronaut Declarative HTTP Client |
| Metrics       | Micrometer → Prometheus           |
| Observability | OpenTelemetry (OTLP gRPC)         |
| Build tool    | Gradle (Kotlin DSL)               |

## Project Structure

```
mcp-server/
├── build.gradle.kts
├── settings.gradle.kts
├── Dockerfile
├── .env.example
└── src/
    └── main/
        ├── kotlin/com/company/mcpserver/
        │   ├── Application.kt
        │   ├── controller/
        │   │   └── McpToolController.kt   # POST /mcp/tool/invoke
        │   ├── service/
        │   │   └── McpToolService.kt      # Tool name → external API routing
        │   ├── client/
        │   │   └── ExternalApiClient.kt   # Declarative HTTP client for external API
        │   └── config/                    # Additional Micronaut bean config
        └── resources/
            └── application.yml
```

## API

### `GET /health`

Service liveness check. No authentication required.

---

### `POST /mcp/tool/invoke`

Invokes a named tool and returns its result.

> **Internal only.** This endpoint must not be exposed to the public internet — only the Agent Brain should call it (via private network / VPC peering).

The W3C `traceparent` header from the Agent Brain is automatically extracted by Micronaut's OTel instrumentation, placing this call in the same distributed trace.

**Request body**
```json
{
  "toolName": "get_resource",
  "parameters": {
    "id": "abc-123"
  }
}
```

**Response body**
```json
{
  "toolName": "get_resource",
  "result": {
    "id": "abc-123",
    "status": "active",
    "name": "Example Resource"
  }
}
```

**Error responses**

| Status | Cause |
|---|---|
| `400 Bad Request` | `toolName` is blank or a required parameter is missing |
| `500 Internal Server Error` | Unknown tool name or external API error |

---

### `GET /prometheus`

Micrometer metrics in Prometheus exposition format.

## Adding a New Tool

1. Add a new method to `ExternalApiClient` for the external API endpoint:

```kotlin
@Get("/orders/{id}")
fun getOrder(
    @PathVariable id: String,
    @Header("X-Api-Key") apiKey: String,
): Mono<Map<String, Any>>
```

2. Add a routing entry in `McpToolService.invoke`:

```kotlin
"get_order" -> {
    val id = parameters["id"]?.toString()
        ?: return Mono.error(IllegalArgumentException("Missing parameter: id"))
    externalApiClient.getOrder(id = id, apiKey = apiKey)
}
```

3. Update the Agent Brain's router prompt so it knows the new tool exists.

## Environment Variables

Copy `.env.example` to `.env` and fill in the required values.

| Variable | Required | Default | Description |
|---|---|---|---|
| `EXTERNAL_API_BASE_URL` | ✅ | `https://api.example.com` | Base URL of the target external API |
| `EXTERNAL_API_KEY` | ✅ | `changeme` | API key for the external API |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | | `http://localhost:4317` | OTel Collector OTLP gRPC endpoint |
| `OTEL_EXPORTER_OTLP_AUTH_HEADER` | | — | Optional Basic auth header for the collector |

## Local Development

### With Docker Compose (recommended)

Run from the repo root:

```bash
docker compose up --build mcp-server
```

### Standalone

```bash
cd mcp-server

# Copy and configure environment
cp .env.example .env
# Edit .env — set EXTERNAL_API_BASE_URL, EXTERNAL_API_KEY

# Build and run
./gradlew run
```

The service starts on port **8002**.

### Building a Docker image manually

```bash
./gradlew dockerBuild
docker run -p 8002:8002 --env-file .env mcp-server
```

## Testing

```bash
./gradlew test
```

## Observability

- **Traces** — every inbound call from the Agent Brain and every outbound external API call is automatically instrumented by `micronaut-tracing-opentelemetry-http`. All spans are children of the originating trace started at the API Facade.
- **Metrics** — request counts, latencies, and JVM metrics are available at `/prometheus`.
- **Logs** — structured logs on stdout at `DEBUG` level for `com.company.mcpserver`; forwarded to Grafana Loki via the OTel Collector.

