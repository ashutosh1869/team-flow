from functools import lru_cache
from pydantic_settings import BaseSettings,SettingsConfigDict

class Settings(BaseSettings):
    model_config= SettingsConfigDict(
        env_file=".env",
        env_file_encoding = "utf-8",
        extra="ignore"
    )
    app_name: str = "TeamFlow API"
    environment: str = "development"
    api_version: str = "v1"


    # Database configuration

    db_host: str="localhost"
    db_port:int=5433
    db_name:str="teamflow"
    db_user:str="teamflow_user"
    db_password:str

    jwt_secret_key: str
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

@lru_cache
def get_settings() -> Settings:
    return Settings()