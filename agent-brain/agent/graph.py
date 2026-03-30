"""
LangGraph Agent Graph — the core decision-making loop.

Graph topology:
  START → router → [rag_node | mcp_node | sanitizer_node | responder_node]

The router uses an LLM function-calling step to decide which node to invoke.
After MCP or RAG calls, the router runs again to decide whether to sanitize,
call another tool, or respond. This cycle continues until the agent decides
to call the responder.
"""
import logging
from typing import Literal

from langchain_openai import ChatOpenAI
from langchain.schema import SystemMessage
from langgraph.graph import StateGraph, START, END

from agent_brain.agent.state import AgentState
from agent_brain.agent.tools.rag_tool import rag_lookup
from agent_brain.agent.tools.mcp_tool import mcp_call
from agent_brain.agent.tools.pii_sanitizer import sanitize_pii
from agent_brain.config import settings

logger = logging.getLogger(__name__)

ROUTER_SYSTEM_PROMPT = """
You are an intelligent routing assistant. Based on the conversation
history and the user's request, decide which action to take next.

Available actions:
- "rag": Retrieve information from the internal knowledge base (use for general knowledge queries)
- "mcp": Call an external API via the MCP Server (use for real-time or user-specific data)
- "sanitize": Sanitize PII/PCI from the last tool response (always do this before responding if MCP was called)
- "respond": Generate the final answer and end the conversation turn

Reply with ONLY one of: rag, mcp, sanitize, respond
"""


def _get_router_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model="gpt-4o",
        temperature=0,
        openai_api_key=settings.openai_api_key,
    )


# ---------------------------------------------------------------------------
# Graph nodes
# ---------------------------------------------------------------------------

async def router_node(state: AgentState) -> dict:
    """
    Uses an LLM to decide the next action.
    The decision is stored back into the messages list as a routing hint.
    """
    llm = _get_router_llm()
    messages = [SystemMessage(content=ROUTER_SYSTEM_PROMPT)] + state["messages"]
    response = await llm.ainvoke(messages)
    decision = response.content.strip().lower()
    logger.info("Router decided: %s", decision)
    # Store the decision so the conditional edge can read it
    return {"messages": [response], "_next": decision}


async def rag_node(state: AgentState) -> dict:
    """Calls the RAG vector store and stores the result."""
    last_human_msg = state["messages"][-1].content
    result = rag_lookup(query=last_human_msg)
    return {"raw_tool_response": result}


async def mcp_node(state: AgentState) -> dict:
    """
    Calls the MCP Server. In a real implementation the agent would extract
    tool_name + parameters from the conversation. Here we use a placeholder.
    """
    last_human_msg = state["messages"][-1].content
    # TODO: Extract tool_name and parameters from LLM structured output
    result = await mcp_call(tool_name="default_tool", parameters={"query": last_human_msg})
    return {"raw_tool_response": result, "pii_sanitized": False}


async def sanitizer_node(state: AgentState) -> dict:
    """Runs PII sanitization on the raw tool response."""
    raw = state.get("raw_tool_response", "")
    sanitized = await sanitize_pii(raw)
    return {"raw_tool_response": sanitized, "pii_sanitized": True}


async def responder_node(state: AgentState) -> dict:
    """Generates the final answer to return to the API Facade."""
    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.3,
        openai_api_key=settings.openai_api_key,
    )
    context = state.get("raw_tool_response", "")
    messages = state["messages"]
    if context:
        from langchain.schema import SystemMessage as SM
        messages = [SM(content=f"Use this context to answer:\n\n{context}")] + messages

    response = await llm.ainvoke(messages)
    return {"final_answer": response.content, "messages": [response]}


# ---------------------------------------------------------------------------
# Conditional edge — routes after the router node runs
# ---------------------------------------------------------------------------

def route_after_router(state: AgentState) -> Literal["rag_node", "mcp_node", "sanitizer_node", "responder_node"]:
    last_msg = state["messages"][-1]
    decision = getattr(last_msg, "content", "respond").strip().lower()
    mapping = {
        "rag": "rag_node",
        "mcp": "mcp_node",
        "sanitize": "sanitizer_node",
        "respond": "responder_node",
    }
    return mapping.get(decision, "responder_node")


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("router_node", router_node)
    graph.add_node("rag_node", rag_node)
    graph.add_node("mcp_node", mcp_node)
    graph.add_node("sanitizer_node", sanitizer_node)
    graph.add_node("responder_node", responder_node)

    graph.add_edge(START, "router_node")
    graph.add_conditional_edges("router_node", route_after_router)

    # After tool calls, always return to the router for another decision cycle
    graph.add_edge("rag_node", "router_node")
    graph.add_edge("mcp_node", "router_node")
    graph.add_edge("sanitizer_node", "router_node")
    graph.add_edge("responder_node", END)

    return graph.compile()


# Singleton compiled graph — instantiated once at startup
agent_graph = build_graph()
