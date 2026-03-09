from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="rag-search-system", alias="APP_NAME")
    app_env: str = Field(default="dev", alias="APP_ENV")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@db:5432/app",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://redis:6379/0", alias="REDIS_URL")

    ollama_base_url: str = Field(default="http://ollama:11434", alias="OLLAMA_BASE_URL")
    ollama_chat_model: str = Field(default="llama3.1", alias="OLLAMA_CHAT_MODEL")
    ollama_embed_model: str = Field(
        default="nomic-embed-text", alias="OLLAMA_EMBED_MODEL"
    )
    ollama_timeout_seconds: int = 120
    ollama_chat_timeout_seconds: int = Field(default=300, alias="OLLAMA_CHAT_TIMEOUT_SECONDS")
    ollama_embed_timeout_seconds: int = Field(default=120, alias="OLLAMA_EMBED_TIMEOUT_SECONDS")

    yandex_search_api_key: str = Field(default="", alias="YANDEX_SEARCH_API_KEY")
    yandex_search_folder_id: str = Field(default="", alias="YANDEX_SEARCH_FOLDER_ID")
    yandex_search_endpoint: str = Field(
        default="https://yandex.ru/search/xml",
        alias="YANDEX_SEARCH_ENDPOINT",
    )

    crawler_user_agent: str = Field(default="MyCrawler/0.1", alias="CRAWLER_USER_AGENT")
    crawler_timeout: int = Field(default=20, alias="CRAWLER_TIMEOUT")
    crawler_max_bytes: int = Field(default=2_000_000, alias="CRAWLER_MAX_BYTES")
    crawler_max_redirects: int = 5
    crawler_respect_robots: bool = True
    crawler_verify_ssl: bool = Field(default=True, alias="CRAWLER_VERIFY_SSL")
    
    inline_crawl_limit: int = Field(default=20, alias="INLINE_CRAWL_LIMIT")
    search_limit: int = Field(default=20, alias="SEARCH_LIMIT")
    recrawl_ttl_days: int = Field(default=30, alias="RECRAWL_TTL_DAYS")
    question_similarity_threshold: float = Field(default=0.90, alias="QUESTION_SIMILARITY_THRESHOLD")
    max_sources_in_answer: int = Field(default=5, alias="MAX_SOURCES_IN_ANSWER")    

    chunk_size: int = Field(default=1200, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=200, alias="CHUNK_OVERLAP")
    top_k: int = Field(default=5, alias="TOP_K")

    vector_dimensions: int = 768
    search_source_name: str = "yandex"

    enable_redis: bool = False
    tavily_api_key: str | None = Field(default=None, alias="TAVILY_API_KEY")
    search_provider: str = Field(default="mock", alias="SEARCH_PROVIDER")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
