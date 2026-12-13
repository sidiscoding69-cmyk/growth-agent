"""Local and selective cloud AI clients."""

from app.ai.cloud_quality import CloudQualityClient
from app.ai.ollama_client import LocalLLMClient

__all__ = ["LocalLLMClient", "CloudQualityClient"]
