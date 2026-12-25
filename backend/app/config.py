from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_ms: int = Field(default=45000, ge=1000, le=180000)
    gemini_max_attempts: int = Field(default=4, ge=1, le=6)
    tavily_api_key: str = ""
    database_url: str = "sqlite:///./business_strategy.db"
    demo_mode: bool = True
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    session_secret: str = ""
    session_ttl_hours: int = Field(default=72, ge=1, le=720)
    cookie_secure: bool = False
    allow_registration: bool = True
    ai_rate_limit_enabled: bool = True
    ai_rate_limit_per_minute: int = Field(default=15, ge=1, le=240)
    storage_dir: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]

settings = Settings()
