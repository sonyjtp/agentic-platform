"""
FastAPI entrypoint for the Agent Brain.

OpenTelemetry MUST be initialized before any other imports that
instrument libraries (FastAPI, HTTPX, etc.).
"""
# --- MUST be first ---
from observability.otel import setup_telemetry, instrument_app
setup_telemetry()
# ---------------------

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agent_brain.agent.graph import agent_graph
from agent_brain.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan — startup / shutdown hooks
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Agent Brain starting up", extra={"env": settings.app_env})
    yield
    logger.info("Agent Brain shutting down")


# ---------------------------------------------------------------------------
# App definition
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Agent Brain",
    description="LangGraph-powered AI orchestration layer",
    version="0.1.0",
    lifespan=lifespan,
    # Disable Swagger UI in non-dev environments
    docs_url="/docs" if settings.app_env == "development" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production — only allow the Facade's IP
    allow_methods=["POST"],
    allow_headers=["*"],
)

# Instrument FastAPI AFTER the app is created
instrument_app(app)


# ---------------------------------------------------------------------------
# Security — internal secret validation
# ---------------------------------------------------------------------------

def verify_internal_secret(x_internal_secret: str = Header(...)) -> None:
    """
    Ensures requests come only from the API Facade, not the public internet.
    The Facade stamps every forwarded request with this header.
    """
    if x_internal_secret != settings.expected_internal_secret:
        raise HTTPException(status_code=403, detail="Forbidden: invalid internal secret")


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class InvokeRequest(BaseModel):
    prompt: str
    session_id: str = ""


class InvokeResponse(BaseModel):
    answer: str
    session_id: str

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "agent-brain"}


@app.post("/invoke", response_model=InvokeResponse, dependencies=[Depends(verify_internal_secret)])
async def invoke(body: InvokeRequest, request: Request) -> InvokeResponse:
    """
    Main entrypoint. Receives a prompt from the API Facade and runs it
    through the LangGraph agent graph.

    The W3C traceparent header is automatically extracted from the incoming
    request by the OpenTelemetry FastAPI instrumentation — no manual work needed.
    """
    session_id = body.session_id or str(uuid.uuid4())
    traceparent = request.headers.get("traceparent", "")

    logger.info(
        "Invoke received",
        extra={"session_id": session_id, "traceparent": traceparent},
    )

    from langchain.schema import HumanMessage

    initial_state = {
        "messages": [HumanMessage(content=body.prompt)],
        "session_id": session_id,
        "trace_id": traceparent,
        "pii_sanitized": False,
        "raw_tool_response": "",
        "final_answer": "",
    }

    try:
        result = await agent_graph.ainvoke(initial_state)
        answer = result.get("final_answer", "")
        logger.info("Invoke complete", extra={"session_id": session_id})
        return InvokeResponse(answer=answer, session_id=session_id)

    except Exception as exc:
        logger.error("Agent invocation failed", exc_info=True)
        raise HTTPException(status_code=500, detail="Agent error") from exc
