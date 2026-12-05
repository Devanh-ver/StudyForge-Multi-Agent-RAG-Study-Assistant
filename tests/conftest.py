import os
import pytest
from fastapi.testclient import TestClient

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("DATABASE_PATH",str(tmp_path/"test.sqlite3"));monkeypatch.setenv("UPLOAD_DIR",str(tmp_path/"uploads"));monkeypatch.setenv("VECTOR_DIR",str(tmp_path/"vectors"));monkeypatch.setenv("APPROVAL_TOKEN","test-token")
    from backend.config import get_settings
    get_settings.cache_clear()
    from backend.api.main import app
    with TestClient(app) as c:yield c
