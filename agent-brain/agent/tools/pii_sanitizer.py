"""
PII / PCI Sanitizer Tool — scrubs sensitive data from tool responses.

This node is invoked by the LangGraph agent after receiving data from
the MCP Server when the router determines the response may contain PII
or PCI data (names, emails, credit card numbers, SSNs, etc.).

It uses a dedicated LLM call with a strict system prompt to remove or
mask sensitive information before the data is included in the final answer.
"""
import logging
from opentelemetry import trace
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage, SystemMessage

from agent_brain.config import settings

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

SANITIZER_SYSTEM_PROMPT = """You are a data sanitization assistant. Your ONLY job is to
remove or mask Personally Identifiable Information (PII) and Payment Card Industry (PCI)
data from text.

Rules:
- Replace full names with [NAME]
- Replace email addresses with [EMAIL]
- Replace phone numbers with [PHONE]
- Replace physical addresses with [ADDRESS]
- Replace SSNs / national IDs with [SSN]
- Replace credit card numbers with [CARD_NUMBER]
- Replace bank account numbers with [ACCOUNT_NUMBER]
- Replace dates of birth with [DOB]
- Preserve all other non-sensitive information exactly as-is.
- Do NOT summarize, add commentary, or change the structure of the text.
- Return ONLY the sanitized text.
"""


async def sanitize_pii(raw_text: str) -> str:
    """
    Pass raw_text through an LLM sanitization prompt.

    Returns the sanitized version with PII/PCI tokens replaced.
    """
    with tracer.start_as_current_span("pii_sanitizer") as span:
        span.set_attribute("sanitizer.input_length", len(raw_text))

        try:
            llm = ChatOpenAI(
                model="gpt-4o-mini",  # Cheap, fast — good enough for sanitization
                temperature=0,
                openai_api_key=settings.openai_api_key,
            )

            messages = [
                SystemMessage(content=SANITIZER_SYSTEM_PROMPT),
                HumanMessage(content=f"Sanitize the following text:\n\n{raw_text}"),
            ]

            result = await llm.ainvoke(messages)
            sanitized = result.content

            span.set_attribute("sanitizer.output_length", len(sanitized))
            logger.info(
                "PII sanitization complete",
                extra={
                    "input_len": len(raw_text),
                    "output_len": len(sanitized),
                },
            )
            return sanitized

        except Exception as exc:
            span.record_exception(exc)
            span.set_status(trace.StatusCode.ERROR, str(exc))
            logger.error("PII sanitization failed", exc_info=True)
            raise
