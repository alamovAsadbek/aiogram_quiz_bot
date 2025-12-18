# python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    bot_token: str
    database_url: str
    superadmin_phone: str

    class Config:
        env_file = ".env"

settings = Settings()
