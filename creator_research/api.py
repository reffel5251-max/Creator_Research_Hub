"""HTTP API for the first-stage platform management foundation.""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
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
