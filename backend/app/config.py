from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "Email Assistant"
    app_env: str = "development"
    database_url: str = "sqlite:///./emailassistant.db"
    jwt_secret: str = "development-only-change-this-secret"
    bootstrap_email: str = "owner@example.com"
    bootstrap_password: str = "change-this-password"
    field_encryption_key: str = ""
    frontend_origin: str = "http://localhost:8080"
    timezone: str = "Asia/Kolkata"
    max_active_tasks: int = 3
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_background_summaries_enabled: bool = False
    # Sending private email content to a non-Gemini provider requires separate explicit consent.
    email_external_provider_fallback_enabled: bool = False
    gemini_model: str = "gemini-3.8-flash"
    # Additional free-tier providers are opt-in and remain disabled until credentials are configured.
    groq_enabled: bool = False
    groq_zdr_confirmed: bool = False
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    cloudflare_ai_enabled: bool = False
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_model: str = "@cf/zai-org/glm-4.7-flash"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8080/api/oauth/gmail/callback"
    auto_sync_times: str = "08:00,10:00,12:00,14:00,16:00,18:00,20:00"
    initial_sync_days: int = 90
    max_messages_per_sync: int = 500
    cloud_project_id: str = ""
    cloud_region: str = ""
    mail_worker_job: str = ""
    github_worker_token: str = ""
    github_repository: str = "mehulmanu98-png/email-assistant"
    github_worker_ref: str = "main"

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
