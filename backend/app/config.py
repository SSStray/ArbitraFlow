from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def llm_field(name, default=None):
    return Field(
        default, validation_alias=AliasChoices("DISPUTEFLOW_LLM_" + name, "LLM_" + name)
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DISPUTEFLOW_",
        populate_by_name=True,
        env_ignore_empty=True,
        extra="ignore",
    )
    data_dir: Path = Path(".data")
    database_url: str | None = None
    checkpoint_url: str | None = None
    store: Literal["local", "s3"] = "local"
    s3_endpoint: str | None = None
    s3_access_key: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices(
            "DISPUTEFLOW_S3_ACCESS_KEY", "MINIO_ROOT_USER", "AWS_ACCESS_KEY_ID"
        ),
    )
    s3_secret_key: SecretStr | None = Field(
        None,
        validation_alias=AliasChoices(
            "DISPUTEFLOW_S3_SECRET_KEY", "MINIO_ROOT_PASSWORD", "AWS_SECRET_ACCESS_KEY"
        ),
    )
    s3_region: str = "us-east-1"
    redis_url: str | None = None
    rabbitmq_url: str | None = None
    vector_store: Literal["local", "pgvector", "milvus"] = "local"
    vector_allow_fallback: bool = False
    embedding_provider: Literal["local", "openai_compatible"] = "local"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(64, ge=1, le=32768)
    embedding_api_key: SecretStr | None = None
    embedding_base_url: str | None = None
    rerank_provider: Literal["rrf", "api"] = "rrf"
    rerank_url: str | None = None
    rerank_api_key: SecretStr | None = None
    rerank_model: str = "rerank-v3.5"
    milvus_uri: str = "http://localhost:19530"
    milvus_token: SecretStr | None = None
    milvus_collection: str = "disputeflow_policies"
    otlp_endpoint: str | None = None
    langfuse_url: str | None = None
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    admin_token: SecretStr | None = None
    offline: bool = False
    llm_provider_mode: Literal["httpx", "litellm"] = "httpx"
    llm_fallback_models: list[str] = Field(default_factory=list)
    vlm_enabled: bool = False
    vlm_model: str | None = None
    llm_api_key: SecretStr | None = llm_field("API_KEY")
    llm_base_url: str = llm_field("BASE_URL", "https://api.openai.com/v1")
    llm_model: str = llm_field("MODEL", "gpt-4o-mini")
    llm_strong_model: str | None = None
    llm_reasoning_effort: str | None = llm_field("REASONING_EFFORT", None)
    llm_strong_reasoning_effort: str | None = None
    concurrency: int = Field(4, ge=1, le=64)
    timeout_seconds: float = Field(60, gt=0)
    respondent_hours: int = Field(48, ge=1)
    approval_seconds: int = Field(900, ge=1)
    lambda_cost: float = Field(0.12, ge=0)
    origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def is_offline(self):
        return (
            self.offline
            or not self.llm_api_key
            or not self.llm_api_key.get_secret_value()
        )
