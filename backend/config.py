from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")
    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-3.8-flash"
    llm_fallback_model: str = "gemini-3.5-flash"
    llm_timeout_seconds: int = 90
    specialist_url: str = "http://127.0.0.1:8765"
    specialist_timeout_seconds: int = 20
    n8n_webhook_url: str = ""
    n8n_webhook_secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    imap_host: str = ""
    imap_port: int = 993
    imap_username: str = ""
    imap_password: str = ""
    imap_folder: str = "INBOX"
    email_test_recipient: str = ""
    email_verify_timeout_seconds: int = 45
    database_path: str = "data/study_assistant.sqlite3"
    upload_dir: str = "data/uploads"
    vector_dir: str = "data/vector_store"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chunk_size: int = 900
    chunk_overlap: int = 140
    retrieval_top_k: int = 6
    approval_token: str = ""
    log_level: str = "INFO"

    def path(self, value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

@lru_cache
def get_settings() -> Settings:
    return Settings()
