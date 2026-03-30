"""
OpenTelemetry configuration for Agent Brain.
Must be called before any other imports to ensure proper instrumentation.
"""
import logging
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor

from agent_brain.config import settings

logger = logging.getLogger(__name__)


def setup_telemetry() -> None:
    """
    Bootstrap OpenTelemetry tracing.

    Configures a TracerProvider that exports spans via OTLP/gRPC to the
    OpenTelemetry Collector, which forwards them to Grafana Cloud Tempo.

    LangSmith tracing is enabled via environment variables:
        LANGCHAIN_TRACING_V2=true
        LANGCHAIN_API_KEY=...
    These are read automatically by the LangChain/LangGraph runtime.
    """
    resource = Resource.create(
        {
            SERVICE_NAME: settings.otel_service_name,
            SERVICE_VERSION: "0.1.0",
            "deployment.environment": settings.app_env,
        }
    )

    exporter = OTLPSpanExporter(
        endpoint=settings.otel_exporter_otlp_endpoint,
        # Headers are read from OTEL_EXPORTER_OTLP_HEADERS env var automatically,
        # but can be set explicitly here if needed.
    )

    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    # Instrument logging so trace/span IDs appear in every log line
    LoggingInstrumentor().instrument(set_logging_format=True)

    # Instrument HTTPX so all outbound HTTP calls (to MCP Server) are traced
    HTTPXClientInstrumentor().instrument()

    logger.info(
        "OpenTelemetry configured",
        extra={
            "service": settings.otel_service_name,
            "otlp_endpoint": settings.otel_exporter_otlp_endpoint,
        },
    )


def instrument_app(app) -> None:  # type: ignore[type-arg]
    """
    Instrument the FastAPI app after it is created.
    """
    FastAPIInstrumentor.instrument_app(app, tracer_provider=trace.get_tracer_provider())
