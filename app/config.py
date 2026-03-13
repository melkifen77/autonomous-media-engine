from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ------------------------------------------------------------------
    # Infrastructure
    # ------------------------------------------------------------------
    database_url: str = "postgresql+asyncpg://ame:ame_secret@postgres:5432/ame"
    openclaw_gateway_url: str = "http://localhost:18789"

    # ------------------------------------------------------------------
    # Data collectors
    # ------------------------------------------------------------------
    reddit_client_id: str = ""
    reddit_client_secret: str = ""

    # ------------------------------------------------------------------
    # Text generation providers
    # Select active provider via TEXT_PROVIDER env var.
    # Supported values: "openai" | "anthropic" | "none" (auto-detects if blank)
    # ------------------------------------------------------------------
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    text_provider: str = ""   # blank = auto-detect from available keys

    # ------------------------------------------------------------------
    # Video generation providers
    # Select active provider via VIDEO_PROVIDER env var.
    # Supported values: "remotion" | "creatomate" | "none"
    # ------------------------------------------------------------------
    remotion_api_url: str = ""        # e.g. http://localhost:3333
    creatomate_api_key: str = ""
    video_provider: str = "none"

    # ------------------------------------------------------------------
    # Image generation providers
    # Supported values: "stability" | "none"
    # ------------------------------------------------------------------
    stability_api_key: str = ""
    image_provider: str = "none"

    # ------------------------------------------------------------------
    # CORS
    # Comma-separated list of allowed CORS origins. Wildcards are NOT safe
    # with credentials=True (browsers block the request), so enumerate
    # explicit origins.
    # ------------------------------------------------------------------
    allowed_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]


settings = Settings()
