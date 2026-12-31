from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    espocrm_url: str
    frontend_origin: str
    openai_api_key: str
    openai_realtime_model: str
    openai_realtime_voice: str

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
