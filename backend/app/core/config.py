from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = ""
    insforge_url: str = ""
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    kubeconfig_path: str = ""
    frontend_origin: str = "http://localhost:3000"


settings = Settings()
