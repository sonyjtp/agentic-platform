"""
RAG Tool — queries the ChromaDB vector store.

This tool is called by the LangGraph agent when it needs to retrieve
contextual knowledge before crafting a response.
"""
import logging
from opentelemetry import trace

import chromadb
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings

from agent_brain.config import settings

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


def get_vector_store() -> Chroma:
    """
    Return a LangChain Chroma wrapper connected to the running ChromaDB instance.
    """
    client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    embeddings = OpenAIEmbeddings(openai_api_key=settings.openai_api_key)
    return Chroma(
        client=client,
        collection_name=settings.chroma_collection_name,
        embedding_function=embeddings,
    )


def rag_lookup(query: str, top_k: int = 5) -> str:
    """
    Perform a similarity search in the vector store.

    Returns a formatted string of the top-k relevant document chunks.
    This string is injected into the agent's context window.
    """
    with tracer.start_as_current_span("rag_lookup") as span:
        span.set_attribute("rag.query", query)
        span.set_attribute("rag.top_k", top_k)

        try:
            store = get_vector_store()
            results = store.similarity_search(query, k=top_k)

            if not results:
                logger.warning("RAG returned no results", extra={"query": query})
                span.set_attribute("rag.results_count", 0)
                return "No relevant documents found in the knowledge base."

            span.set_attribute("rag.results_count", len(results))
            formatted = "\n\n---\n\n".join(
                f"Source: {doc.metadata.get('source', 'unknown')}\n{doc.page_content}"
                for doc in results
            )
            logger.info("RAG lookup successful", extra={"results": len(results)})
            return formatted

        except Exception as exc:
            span.record_exception(exc)
            span.set_status(trace.StatusCode.ERROR, str(exc))
            logger.error("RAG lookup failed", exc_info=True)
            raise
