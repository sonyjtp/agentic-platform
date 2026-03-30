"""
AgentState — the shared state object carried through the LangGraph graph.

Every node in the graph reads from and writes to this TypedDict.
It is also the contract between the FastAPI layer and the agent.
"""
from typing import Annotated, Any
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    # Conversation history — `add_messages` is a reducer that appends
    # new messages rather than overwriting the list on each graph step.
    messages: Annotated[list[Any], add_messages]

    # Unique ID for the originating HTTP request — used for audit logging
    # and to correlate LangSmith traces with OpenTelemetry spans.
    session_id: str

    # The W3C trace-parent header value propagated from the API Facade.
    # Injected into all outgoing tool calls so Grafana Tempo shows a
    # single end-to-end trace across all three services.
    trace_id: str

    # Set to True after the PII sanitizer tool has run.
    # The responder node checks this before returning data to the Facade.
    pii_sanitized: bool

    # Raw MCP / RAG response stored here so the sanitizer can operate on it.
    raw_tool_response: str

    # Final answer — populated by the responder node.
    final_answer: str
