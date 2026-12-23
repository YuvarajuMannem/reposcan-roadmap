"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Runtime settings for CodeAtlas."""

    groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    mongodb_uri: str = os.getenv("MONGODB_URI", "").strip()
    mongodb_db: str = os.getenv("MONGODB_DB", "codeatlas").strip()
    github_token: str = os.getenv("GITHUB_TOKEN", "").strip()

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and not self.groq_api_key.startswith("your_"))

    @property
    def has_mongodb_uri(self) -> bool:
        return bool(self.mongodb_uri and "<user>" not in self.mongodb_uri)


settings = Settings()
