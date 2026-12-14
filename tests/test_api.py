from fastapi.testclient import TestClient

from creator_research.api import app


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_dashboard_is_available():
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "Creator Research Hub" in response.text


def test_platform_registry_lists_initial_targets():
    with TestClient(app) as client:
        response = client.get("/api/platforms")
    assert response.status_code == 200
    keys = {item["key"] for item in response.json()}
    assert {"xiaohongshu", "douyin", "bilibili", "wechat_channels"} <= keys
    assert all(item["connection_status"] == "not_configured" for item in response.json())


def test_platform_connection_list_starts_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as client:
        response = client.get("/api/platform-connections")
    assert response.status_code == 200
    assert response.json() == []


def test_platform_connection_can_be_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as client:
        response = client.put(
            "/api/platform-connections/xiaohongshu",
            json={"status": "ready", "account_label": "调研账号"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "ready"
        assert response.json()["account_label"] == "调研账号"


def test_unknown_platform_connection_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as client:
        response = client.put(
            "/api/platform-connections/unknown",
            json={"status": "ready"},
        )
    assert response.status_code == 404


def test_research_project_can_be_created(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as client:
        response = client.post(
            "/api/projects",
            json={"name": "AI颜值账号调研", "description": "起号前市场研究"},
        )
        assert response.status_code == 201
        assert response.json()["name"] == "AI颜值账号调研"
        projects = client.get("/api/projects")
    assert projects.status_code == 200
    assert len(projects.json()) == 1
