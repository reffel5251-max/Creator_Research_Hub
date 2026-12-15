"""HTTP API for the local creator research and platform workspace."""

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
from creator_research.xhs_adapter import (
    XhsAdapterError,
    online_search_configured,
    search_notes,
)
from creator_research.xhs_service import (
    find_xhs_notes,
    import_xhs_notes,
    store_xhs_rows,
)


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
    """Return platform slots, adapter stages, and connection states."""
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


@app.post("/api/xhs/import")
def import_notes(
    project: int, data: bytes = Body(media_type="application/octet-stream")
):
    try:
        return {"count": import_xhs_notes(project, data)}
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception:
        raise HTTPException(422, "请使用正确的笔记 Excel，最多 5000 行") from None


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
    return {"count": store_xhs_rows(payload.project_id, notes)}


@app.get("/api/xhs/status")
def xhs_status() -> dict[str, bool]:
    """Report available integration modes without returning local secrets."""
    return {"workbook_import": True, "online_search": online_search_configured()}


@app.get("/api/xhs/notes")
def find_notes(
    project: int,
    q: str = "",
    sort: Literal["导入", "点赞", "收藏", "评论"] = "导入",
    kind: str = "",
    page: int = Query(1, ge=1, le=1000000),
):
    return find_xhs_notes(project, q, sort, kind, page)
