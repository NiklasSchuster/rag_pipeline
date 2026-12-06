"""Settings from environment variables (or a .env file). Each can be set as FAQ_<NAME>."""

from functools import lru_cache

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FAQ_", env_file=".env", extra="ignore")

    # The Mistral API key. Read from MISTRAL_API_KEY, or LLM_API_KEY.
    api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("MISTRAL_API_KEY", "LLM_API_KEY")
    )
    model: str = "mistral-small-latest"
    temperature: float = 0.0
    max_tokens: int = 1024
    top_k: int = 3  # how many document sections the search tool returns

    # Retrieval (see retriever.py)
    use_embeddings: bool = True  # False = keyword search (BM25) only, no embedding API calls
    embedding_model: str = "mistral-embed"
    docs_bucket: str | None = None  # set (e.g. by ECS) to load the documents from S3
    docs_prefix: str = "docs/"


@lru_cache
def get_settings() -> Settings:
    return Settings()
