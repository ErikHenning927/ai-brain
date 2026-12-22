from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str = ""
    openai_default_model: str = "gpt-6.2-sol"
    openai_available_models: str = "gpt-6.3-astra,gpt-6.2-sol,gpt-6.2-astra,gpt-5.5,gpt-5.5-pro,gpt-5.4,gpt-5.4-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    database_url: str = "postgresql+psycopg://henning:henning_secret@localhost:5435/henning"
    redis_url: str = "redis://localhost:6385/0"

    jwt_secret_key: str = "henning-dev-jwt-secret-change-in-production-2026"
    tenant_vault_master_key: str = "SGVubmluZ011bHRpVGVuYW50VmF1bHRNYXN0ZXJLZXkyMDI2"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5174,http://localhost:5173,http://127.0.0.1:5174"

    github_token: str = ""
    linkedin_access_token: str = ""
    linkedin_person_urn: str = ""
    portfolio_path: str = ""

    @property
    def available_models_list(self) -> list[str]:
        return [m.strip() for m in self.openai_available_models.split(",") if m.strip()]

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def exports_dir(self) -> Path:
        p = Path(__file__).resolve().parents[2] / "storage" / "exports"
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
