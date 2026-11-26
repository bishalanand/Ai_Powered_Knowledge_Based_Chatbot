
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # MySQL configuration
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str
    MYSQL_PASSWORD: str
    MYSQL_DATABASE: str = "pdf_chatbot_v2"

    # Pinecone configuration
    PINECONE_API_KEY: str | None = None
    PINECONE_INDEX_NAME: str | None = None

    # Groq configuration
    GROQ_API_KEY: str | None = None
    GROQ_MODEL_NAME: str = "llama-3.1-8b-instant"


    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
