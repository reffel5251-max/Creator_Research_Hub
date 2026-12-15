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
    xhs = next(item for item in response.json() if item["key"] == "xiaohongshu")
    assert xhs["status"] == "partial"
    assert xhs["capabilities"] == ["keyword_search"]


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


def test_xhs_import(tmp_path, monkeypatch):
    from io import BytesIO
    from openpyxl import Workbook
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "notes.sqlite3"))
    book = Workbook()
    book.active.append(["笔记id", "标题", "昵称", "点赞数量", "笔记url"])
    for i in range(22):
        book.active.append([str(i), "穿搭", "作者", str(i), "private-url"])
    data = BytesIO()
    book.save(data)
    with TestClient(app) as client:
        for name in ("a", "b"):
            client.post("/api/projects", json={"name": name})
        for project in (1, 1, 2):
            result = client.post(f"/api/xhs/import?project={project}", content=data.getvalue(),
                                 headers={"Content-Type": "application/octet-stream"})
            assert result.json() == {"count": 22}
        res = client.get("/api/xhs/notes?project=1&q=作者&sort=点赞")
        assert "private-url" not in res.text
        assert res.json()[0]["source_url"].endswith("/21")
        assert len(client.get("/api/xhs/notes?project=2&page=2").json()) == 2
        assert client.post("/api/xhs/import?project=1", content=b"bad",
                           headers={"Content-Type": "application/octet-stream"}).status_code == 422


def test_xhs_online_search_archives_normalized_results(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "online.sqlite3"))
    monkeypatch.setattr(
        "creator_research.api.search_notes",
        lambda query, limit, sort, note_type: [{
            "external_id": "abc123",
            "content_type": "图集",
            "title": query,
            "description": "desc",
            "source_url": "https://www.xiaohongshu.com/explore/abc123",
            "published_at": None,
            "metrics": {"点赞": 12, "收藏": 3, "评论": 1, "分享": 0},
            "raw": {"昵称": "作者", "标签": ["ai"], "用户id": "u1"},
        }],
    )
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "在线调研"}).json()["id"]
        response = client.post("/api/xhs/search", json={"project_id": project, "query": "ai"})
        assert response.status_code == 200
        assert response.json() == {"count": 1}
        assert client.get(f"/api/xhs/notes?project={project}").json()[0]["title"] == "ai"


def test_xhs_online_search_reports_missing_runtime_config(tmp_path, monkeypatch):
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "config.sqlite3"))
    monkeypatch.delenv("SPIDER_XHS_PATH", raising=False)
    monkeypatch.delenv("XHS_COOKIES", raising=False)
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "配置检查"}).json()["id"]
        response = client.post("/api/xhs/search", json={"project_id": project, "query": "ai"})
    assert response.status_code == 503
    assert "SPIDER_XHS_PATH" in response.json()["detail"] or "XHS_COOKIES" in response.json()["detail"]


def test_xhs_online_status_only_reports_boolean_configuration(tmp_path, monkeypatch):
    checkout = tmp_path / "Spider_XHS"
    (checkout / "apis").mkdir(parents=True)
    (checkout / "apis" / "xhs_pc_apis.py").touch()
    interpreter = tmp_path / "python"
    interpreter.touch()
    monkeypatch.setenv("SPIDER_XHS_PATH", str(checkout))
    monkeypatch.setenv("SPIDER_XHS_PYTHON", str(interpreter))
    monkeypatch.setenv("XHS_COOKIES", "private-cookie-value")
    monkeypatch.setenv("CREATOR_RESEARCH_DB", str(tmp_path / "status.sqlite3"))
    with TestClient(app) as client:
        response = client.get("/api/xhs/status")
    assert response.status_code == 200
    assert response.json() == {"workbook_import": True, "online_search": True}
    assert "private-cookie-value" not in response.text


def test_xhs_adapter_uses_configured_external_runtime_without_cookie_arguments(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from creator_research.xhs_adapter import search_notes

    checkout = tmp_path / "Spider_XHS"
    (checkout / "apis").mkdir(parents=True)
    (checkout / "apis" / "xhs_pc_apis.py").touch()
    interpreter = tmp_path / "python"
    interpreter.touch()
    monkeypatch.setenv("SPIDER_XHS_PATH", str(checkout))
    monkeypatch.setenv("SPIDER_XHS_PYTHON", str(interpreter))
    monkeypatch.setenv("XHS_COOKIES", "private-cookie-value")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured.update(kwargs)
        return SimpleNamespace(
            returncode=0,
            stdout='{"ok": true, "notes": []}\n',
            stderr="",
        )

    monkeypatch.setattr("creator_research.xhs_adapter.subprocess.run", fake_run)
    assert search_notes("ai 穿搭", 20, sort=2, note_type=1) == []
    assert "private-cookie-value" not in " ".join(captured["args"])
    assert "private-cookie-value" not in captured["input"]
    assert captured["env"]["XHS_COOKIES"] == "private-cookie-value"
    assert captured["cwd"] == str(checkout)
    assert '"query": "ai 穿搭"' in captured["input"]


def test_xhs_adapter_normalizes_online_search_items():
    from creator_research.xhs_adapter import normalize_search_item

    note = normalize_search_item({
        "id": "note-1",
        "note_card": {
            "type": "normal",
            "display_title": "AI 穿搭灵感",
            "desc": "春日搭配",
            "time": 1_700_000_000_000,
            "user": {"nickname": "作者", "user_id": "user-1"},
            "tag_list": [{"name": "AI"}, {"name": "穿搭"}],
            "interact_info": {
                "liked_count": "1,200",
                "collected_count": "35",
                "comment_count": "7",
                "share_count": "2",
            },
        },
    })
    assert note["external_id"] == "note-1"
    assert note["content_type"] == "图集"
    assert note["metrics"] == {"点赞": 1200, "收藏": 35, "评论": 7, "分享": 2}
    assert note["raw"] == {"昵称": "作者", "标签": ["AI", "穿搭"], "用户id": "user-1"}
    assert normalize_search_item({"note_card": {}}) is None


def test_xhs_adapter_does_not_return_upstream_error_output(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import pytest

    from creator_research.xhs_adapter import XhsAdapterError, search_notes

    checkout = tmp_path / "Spider_XHS"
    (checkout / "apis").mkdir(parents=True)
    (checkout / "apis" / "xhs_pc_apis.py").touch()
    interpreter = tmp_path / "python"
    interpreter.touch()
    monkeypatch.setenv("SPIDER_XHS_PATH", str(checkout))
    monkeypatch.setenv("SPIDER_XHS_PYTHON", str(interpreter))
    monkeypatch.setenv("XHS_COOKIES", "private-cookie-value")
    monkeypatch.setattr(
        "creator_research.xhs_adapter.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1, stdout="", stderr="private-cookie-value"
        ),
    )
    with pytest.raises(XhsAdapterError) as error:
        search_notes("test", 1)
    assert "private-cookie-value" not in str(error.value)


def test_xhs_bridge_runs_against_a_fake_local_upstream(tmp_path):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    checkout = tmp_path / "Spider_XHS"
    (checkout / "apis").mkdir(parents=True)
    (checkout / "apis" / "__init__.py").write_text("")
    (checkout / "apis" / "xhs_pc_apis.py").write_text(
        "class XHS_Apis:\n"
        "    def __init__(self, auth): pass\n"
        "    def search_some_note(self, query, limit, sort_type_choice=0, note_type=0):\n"
        "        return True, '', [{'id': 'fake-id', 'note_card': {'type': 'normal', 'title': query}}]\n"
    )
    (checkout / "xhs_utils" / "xhs_pc").mkdir(parents=True)
    (checkout / "xhs_utils" / "__init__.py").write_text("")
    (checkout / "xhs_utils" / "xhs_pc" / "__init__.py").write_text(
        "class XHSPcAuth:\n"
        "    @classmethod\n"
        "    def from_cookie(cls, cookie): return cls()\n"
    )
    environment = os.environ.copy()
    environment["SPIDER_XHS_PATH"] = str(checkout)
    environment["XHS_COOKIES"] = "private-cookie-value"
    bridge = Path(__file__).parents[1] / "creator_research" / "xhs_bridge.py"
    response = subprocess.run(
        [sys.executable, str(bridge)],
        cwd=str(checkout),
        env=environment,
        input=json.dumps({"query": "ai 穿搭", "limit": 10, "sort": 0, "note_type": 0}),
        capture_output=True,
        text=True,
        check=False,
    )
    assert response.returncode == 0
    result = json.loads(response.stdout)
    assert result["ok"] is True
    assert result["notes"][0]["external_id"] == "fake-id"
    assert result["notes"][0]["title"] == "ai 穿搭"
    assert "private-cookie-value" not in response.stdout
