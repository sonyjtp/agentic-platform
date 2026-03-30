from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_env: str = "development"
    app_port: int = 8001

    # OpenAI
    openai_api_key: str

    # LangSmith — values are read by LangChain automatically via env vars.
    # They are declared here so pydantic-settings validates they are present.
    langchain_tracing_v2: str = "true"
    langchain_api_key: str = ""
    langchain_project: str = "agent-brain"

    # ChromaDB
    chroma_host: str = "localhost"
    chroma_port: int = 8000
    chroma_collection_name: str = "knowledge_base"

    # MCP Server
    mcp_server_url: str = "http://localhost:8002"

    # OpenTelemetry
    otel_service_name: str = "agent-brain"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"

    # Internal secret — the Facade stamps this on every inbound request.
    # so the Brain can reject calls that didn't come through the Facade.
    expected_internal_secret: str = "change-me"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
