"""
MCP Tool — calls the MCP Server to execute external API actions.

The agent uses this tool when it needs to interact with the external
system (e.g., fetch customer data, trigger a workflow).

W3C trace-parent context is injected into the outgoing request headers
so that the MCP Server participates in the same Grafana Tempo trace.
"""
import logging
import httpx
from opentelemetry import trace
from opentelemetry.propagate import inject

from agent_brain.config import settings

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


async def mcp_call(tool_name: str, parameters: dict) -> str:
    """
    Invoke a named tool on the MCP Server and return the raw response body.

    Args:
        tool_name: The logical tool name the MCP Server understands
                   (e.g. "get_customer_profile", "submit_order").
        parameters: Key-value pairs forwarded to the MCP Server as the
                    tool invocation payload.

    Returns:
        The MCP Server's response as a JSON string. This is stored in
        AgentState.raw_tool_response for optional PII sanitization.
    """
    with tracer.start_as_current_span("mcp_call") as span:
        span.set_attribute("mcp.tool_name", tool_name)
        span.set_attribute("mcp.server_url", settings.mcp_server_url)

        # Inject the current trace context into outgoing headers so the
        # MCP Server (Micronaut) continues the same distributed trace.
        headers: dict[str, str] = {"Content-Type": "application/json"}
        inject(headers)  # adds W3C traceparent / tracestate

        payload = {"tool_name": tool_name, "parameters": parameters}

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{settings.mcp_server_url}/mcp/tool/invoke",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()

            span.set_attribute("mcp.http_status", response.status_code)
            logger.info(
                "MCP call succeeded",
                extra={"tool": tool_name, "status": response.status_code},
            )
            return response.text

        except httpx.HTTPStatusError as exc:
            span.record_exception(exc)
            span.set_status(trace.StatusCode.ERROR, str(exc))
            logger.error("MCP call HTTP error", exc_info=True)
            raise

        except Exception as exc:
            span.record_exception(exc)
            span.set_status(trace.StatusCode.ERROR, str(exc))
            logger.error("MCP call failed", exc_info=True)
            raise
