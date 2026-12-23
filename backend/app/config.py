import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent


def find_dataset_dir() -> Path:
    """Locate the official dataset both in the repo layout and inside the Docker image."""
    override = os.environ.get("DATASET_DIR")
    candidates = [Path(override)] if override else []
    candidates += [PROJECT_ROOT / "dataset", BACKEND_ROOT / "dataset", Path.cwd() / "dataset"]
    for candidate in candidates:
        if (candidate / "restaurants.json").exists():
            return candidate
    raise FileNotFoundError(
        "Official dataset not found. Expected restaurants.json in one of: "
        + ", ".join(str(c) for c in candidates)
    )


class Settings(BaseSettings):
    app_name: str = "Twiggy Genie"
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'twiggy.db'}"
    jwt_secret: str = "change-this-local-development-secret"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 720
    eval_token_enabled: bool = True
    eval_token_requests_per_minute: int = Field(default=60, ge=1, le=10000)

    # Browser origins allowed to call the API. Comma separated, exact origins.
    cors_origins: str = (
        "http://localhost:8080,http://127.0.0.1:8080,"
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8501,http://127.0.0.1:8501"
    )
    # Regex for hosted frontend origins (Lovable preview and published domains by default).
    cors_origin_regex: str = r"https://([a-z0-9-]+\.)*(lovable\.app|lovableproject\.com|lovable\.dev)"

    # LLM configuration. Any OpenAI-compatible chat-completions endpoint with tool calling.
    # llm_provider: none | openai | groq | openrouter | gemini | custom
    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = Field(default=45.0, gt=0, le=300)
    llm_max_steps: int = Field(default=8, ge=1, le=20)
    llm_max_output_tokens: int = Field(default=1024, ge=128, le=8192)
    llm_max_concurrent_requests: int = Field(default=1, ge=1, le=32)
    llm_requests_per_minute: int = Field(default=0, ge=0)
    llm_tokens_per_minute: int = Field(default=0, ge=0)
    llm_max_retries: int = Field(default=1, ge=0, le=5)
    llm_max_wait_seconds: float = Field(default=5.0, ge=0, le=60)
    llm_input_cost_per_million: float = 0.0
    llm_output_cost_per_million: float = 0.0
    # Backward compatible names from the original project.
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Where the Genie agent reaches the MCP endpoint (its own server by default).
    mcp_base_url: str = ""

    # Order status simulator: seconds between lifecycle steps.
    simulator_step_seconds: int = 30
    confirmation_ttl_minutes: int = 10
    high_value_threshold: float = 2000.0
    # The assignment defines no delivery fee, and its budget checks are on the order total, so the
    # default is free delivery. Set DELIVERY_FEE=35 to charge one; budgets then include it.
    delivery_fee: float = 0.0

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url.strip()
        # Render / Railway / Neon hand out postgres:// or postgresql:// URLs.
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def resolved_mcp_base_url(self) -> str:
        if self.mcp_base_url:
            return self.mcp_base_url.rstrip("/")
        return f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip().rstrip("/") for item in self.cors_origins.split(",") if item.strip()]

    @property
    def uses_default_secret(self) -> bool:
        return self.jwt_secret in {
            "change-this-local-development-secret",
            "replace-with-a-long-random-secret",
            "local-compose-development-secret-change-me",
            "",
        }


LLM_PRESETS = {
    "openai": ("https://api.openai.com/v1", "gpt-5.4-mini"),
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "openrouter": ("https://openrouter.ai/api/v1", "openai/gpt-5.4-mini"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-helium"),
}


def llm_config(s: "Settings") -> dict | None:
    """Return {'base_url','api_key','model','provider'} or None when no LLM is configured."""
    provider = (s.llm_provider or "none").strip().lower()
    if provider in {"none", "", "off", "deterministic"}:
        return None
    api_key = s.llm_api_key or s.openai_api_key
    if not api_key:
        return None
    preset_url, preset_model = LLM_PRESETS.get(provider, ("", ""))
    base_url = s.llm_base_url or preset_url
    model = s.llm_model or (s.openai_model if provider == "openai" else preset_model)
    if not base_url or not model:
        return None
    return {"provider": provider, "base_url": base_url.rstrip("/"), "api_key": api_key, "model": model}


settings = Settings()
