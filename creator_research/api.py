"""HTTP API for the first-stage platform management foundation."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from creator_research.database import (
    create_project,
    initialize_database,
    list_platform_connections,
    list_projects,
    save_platform_connection,
)
from creator_research.platforms import PLATFORMS
from creator_research.xhs_adapter import XhsAdapterError, search_notes


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Creator Research Hub",
    description="本地多平台自媒体市场调研管理平台",
    version="0.1.0",
    lifespan=lifespan,
)

INDEX_FILE = Path(__file__).parent / "static" / "index.html"


class ConnectionUpdate(BaseModel):
    status: Literal["not_configured", "ready", "disabled", "error"]
    account_label: str = Field(default="", max_length=120)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)


class XhsSearchRequest(BaseModel):
    project_id: int = Field(gt=0)
    query: str = Field(min_length=1, max_length=100)
    limit: int = Field(default=20, ge=1, le=50)
    sort: Literal[0, 1, 2, 3, 4] = 0
    note_type: Literal[0, 1, 2] = 0


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(INDEX_FILE)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/platforms")
def platforms() -> list[dict[str, object]]:
    """Return supported platform slots and planned capability areas."""
    connection_states = {
        row["platform_key"]: row for row in list_platform_connections()
    }
    return [
        {
            **platform,
            "connection_status": connection_states.get(
                platform["key"], {}
            ).get("status", "not_configured"),
        }
        for platform in PLATFORMS
    ]


@app.get("/api/platform-connections")
def platform_connections() -> list[dict[str, str]]:
    """Return locally recorded platform connection states."""
    return list_platform_connections()


@app.put("/api/platform-connections/{platform_key}")
def update_platform_connection(
    platform_key: str, payload: ConnectionUpdate
) -> dict[str, str]:
    """Record a platform's local connection state without storing credentials."""
    if platform_key not in {platform["key"] for platform in PLATFORMS}:
        raise HTTPException(status_code=404, detail="Unknown platform")
    return save_platform_connection(
        platform_key, payload.status, payload.account_label.strip()
    )


@app.get("/api/projects")
def projects() -> list[dict[str, object]]:
    return list_projects()


@app.post("/api/projects", status_code=201)
def add_project(payload: ProjectCreate) -> dict[str, object]:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Project name cannot be blank")
    return create_project(name, payload.description.strip())

# Spider_XHS note workbook and optional online adapter
import json
import re
from io import BytesIO
from zipfile import ZipFile

from creator_research.database import connect


def parse_notes(data):
    from openpyxl import load_workbook

    with ZipFile(BytesIO(data)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 32000000:
            raise ValueError
    book = load_workbook(BytesIO(data), read_only=True, data_only=True, keep_links=False)
    notes = {}
    try:
        rows = book.active.iter_rows(values_only=True, max_col=40)
        headers = list(next(rows))
        if not {"笔记id", "标题", "昵称"} <= set(headers):
            raise ValueError
        for number, row in enumerate(rows, 2):
            if number > 5001:
                raise ValueError
            if not any(row):
                continue
            fields = {k: str(v).strip() for k, v in zip(headers, row) if v is not None}
            key = fields.get("笔记id", "")
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", key):
                raise HTTPException(422, f"第 {number} 行笔记 ID 无效")
            metrics = {}
            for label in ("点赞", "收藏", "评论", "分享"):
                value = fields.get(label + "数量", "").replace(",", "")
                metrics[label] = int(value) if re.fullmatch(r"[0-9]{1,15}", value) else None
            notes[key] = (key, fields.get("笔记类型", ""), fields.get("标题", ""),
                          fields.get("描述", ""), "https://www.xiaohongshu.com/explore/" + key,
                          fields.get("上传时间"), json.dumps(metrics, ensure_ascii=False),
                          json.dumps({k: fields.get(k, "") for k in ("昵称", "标签", "用户id")},
                                     ensure_ascii=False))
        if not notes:
            raise ValueError
        return notes.values()
    finally:
        book.close()


def _store_xhs_rows(project: int, rows) -> int:
    rows = list(rows)
    with connect() as db:
        if not db.execute("SELECT id FROM research_projects WHERE id=?", (project,)).fetchone():
            raise HTTPException(404, "请先创建或选择项目")
        db.execute("""CREATE TABLE IF NOT EXISTS note_projects(
            project INTEGER, item INTEGER, PRIMARY KEY(project,item))""")
        for row in rows:
            db.execute("""INSERT INTO content_items(platform_key, external_id, content_type,
                title, description, source_url, published_at, metrics_json, raw_json)
                VALUES ('xiaohongshu',?,?,?,?,?,?,?,?)
                ON CONFLICT(platform_key,external_id) DO UPDATE SET
                content_type=excluded.content_type,title=excluded.title,
                description=excluded.description,source_url=excluded.source_url,
                published_at=excluded.published_at, metrics_json=excluded.metrics_json,
                raw_json=excluded.raw_json,last_seen_at=CURRENT_TIMESTAMP""", row)
            db.execute("""INSERT OR IGNORE INTO note_projects SELECT ?,id FROM content_items
                WHERE platform_key='xiaohongshu' AND external_id=?""", (project, row[0]))
    return len(rows)


def _normalized_to_row(note):
    return (
        note["external_id"], note.get("content_type", "unknown"), note.get("title", ""),
        note.get("description", ""), note.get("source_url", ""), note.get("published_at"),
        json.dumps(note.get("metrics", {}), ensure_ascii=False),
        json.dumps(note.get("raw", {}), ensure_ascii=False),
    )


@app.post("/api/xhs/import")
def import_notes(project: int, data: bytes = Body(media_type="application/octet-stream")):
    if len(data) > 5000000:
        raise HTTPException(413, "文件请控制在 5 MB 内")
    try:
        notes = parse_notes(data)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "请使用正确的笔记 Excel，最多 5000 行") from None
    return {"count": _store_xhs_rows(project, notes)}


@app.post("/api/xhs/search")
def search_xhs(payload: XhsSearchRequest):
    """Run the optional Spider_XHS bridge and archive normalized notes."""
    projects = list_projects()
    if not any(project["id"] == payload.project_id for project in projects):
        raise HTTPException(404, "请先创建或选择项目")
    query = payload.query.strip()
    if not query:
        raise HTTPException(422, "关键词不能为空")
    try:
        notes = search_notes(query, payload.limit, payload.sort, payload.note_type)
    except XhsAdapterError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"count": _store_xhs_rows(payload.project_id, map(_normalized_to_row, notes))}


@app.get("/api/xhs/notes")
def find_notes(project: int, q: str = "", sort: Literal["导入", "点赞", "收藏", "评论"] = "导入",
               kind: str = "", page: int = Query(1, ge=1, le=1000000)):
    with connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='note_projects'").fetchone():
            return []
        rows = db.execute("""SELECT title,description,source_url,published_at,content_type,
            metrics_json,raw_json,last_seen_at FROM content_items JOIN note_projects ON item=id
            WHERE project=? AND platform_key='xiaohongshu' AND (?='' OR content_type=?)
            AND instr(lower(title||' '||description||' '||json_extract(raw_json,'$.昵称')
                ||' '||json_extract(raw_json,'$.标签')),lower(?))>0
            ORDER BY json_extract(metrics_json,?) DESC,last_seen_at DESC,id DESC LIMIT 21 OFFSET ?""",
            (project, kind, kind, q.strip(), "$." + sort, (page-1)*20))
        return [dict(row) for row in rows]
