"""
Configuration utilities for the memory API service.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Service configuration loaded from environment variables or .env file.
    """

    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/memory",
        description="PostgreSQL connection string",
    )
    embedding_provider: str = Field(
        default="openai",
        description="Embedding backend to use ('openai' or 'sentence_transformers')",
    )
    embedding_model_name: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="SentenceTransformer model used when provider=sentence_transformers",
    )
    openai_api_key: str | None = Field(
        default=None,
        description="OpenAI API key used for hosted embeddings",
    )
    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        description="OpenAI embedding model identifier",
    )
    openai_embedding_dimension: int = Field(
        default=1536,
        description="Vector size for the selected OpenAI embedding model",
        ge=1,
    )
    default_top_k: int = Field(
        default=5, description="Default number of nearest memories to return"
    )
    max_top_k: int = Field(
        default=20, description="Upper bound for number of retrieval results"
    )
    embedding_dimension_override: int | None = Field(
        default=None,
        description=(
            "Force a specific pgvector dimension; defaults to the embedding model size when omitted"
        ),
        ge=1,
    )
    ivfflat_lists: int = Field(
        default=8,
        description="Number of IVF lists for the embedding index (smaller is better for tiny datasets)",
        ge=1,
    )
    ivfflat_probes: int = Field(
        default=8,
        description="Number of IVF lists to probe during search (higher increases recall)",
        ge=1,
    )
    openai_chat_model: str = Field(
        default="gpt-4o",
        description="OpenAI chat model for Buddy AI assistant",
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """
    Cached settings accessor to avoid re-reading environment variables.
    """

    return Settings()
