from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/employee_agent"
    TEST_DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/employee_agent_test"
    TIMEZONE: str = "Asia/Dhaka"
    REPORT_TIME: str = "18:00"
    REFRESH_TIME: str = "09:00"
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    OLLAMA_NUM_CTX: int = 4096
    OLLAMA_NUM_PREDICT: int = 300
    OLLAMA_TIMEOUT_SECONDS: int = 120
    NARRATIVE_ENABLED: bool = True
    RETENTION_DAYS: int = 400


settings = Settings()
