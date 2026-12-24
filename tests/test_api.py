from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_missing_database_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    response = client.get("/api/imports")
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is unavailable."}


def test_database_errors_do_not_leak_connection_details(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone:s3cret@127.0.0.1:1/db")
    response = client.get("/api/imports")
    assert response.status_code == 503
    assert "s3cret" not in response.text
    assert "127.0.0.1" not in response.text
