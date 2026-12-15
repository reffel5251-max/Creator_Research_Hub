"""Workbook import, normalized note storage, and local XHS search."""

import json
import re
from io import BytesIO
from zipfile import ZipFile

from fastapi import HTTPException

from creator_research.database import connect


def parse_xhs_workbook(data: bytes):
    """Parse the supported Spider_XHS export format into normalized rows."""
    from openpyxl import load_workbook

    if len(data) > 5_000_000:
        raise HTTPException(413, "文件请控制在 5 MB 内")
    with ZipFile(BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > 32_000_000:
            raise ValueError("Excel 解压后的内容过大")
    book = load_workbook(
        BytesIO(data), read_only=True, data_only=True, keep_links=False
    )
    notes = {}
    try:
        rows = book.active.iter_rows(values_only=True, max_col=40)
        headers = list(next(rows))
        if not {"笔记id", "标题", "昵称"} <= set(headers):
            raise ValueError("工作表须包含笔记id、标题和昵称列")
        for number, row in enumerate(rows, 2):
            if number > 5001:
                raise ValueError("Excel 最多支持 5000 条笔记")
            if not any(row):
                continue
            fields = {
                key: str(value).strip()
                for key, value in zip(headers, row)
                if key and value is not None
            }
            external_id = fields.get("笔记id", "")
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", external_id):
                raise HTTPException(422, f"第 {number} 行笔记 ID 无效")
            metrics = {}
            for label in ("点赞", "收藏", "评论", "分享"):
                value = fields.get(label + "数量", "").replace(",", "")
                metrics[label] = (
                    int(value) if re.fullmatch(r"[0-9]{1,15}", value) else None
                )
            notes[external_id] = (
                external_id,
                fields.get("笔记类型", ""),
                fields.get("标题", ""),
                fields.get("描述", ""),
                f"https://www.xiaohongshu.com/explore/{external_id}",
                fields.get("上传时间"),
                json.dumps(metrics, ensure_ascii=False),
                json.dumps(
                    {key: fields.get(key, "") for key in ("昵称", "标签", "用户id")},
                    ensure_ascii=False,
                ),
            )
        if not notes:
            raise ValueError("工作表中没有可导入的笔记")
        return list(notes.values())
    finally:
        book.close()


def _normalized_to_row(note):
    return (
        note["external_id"],
        note.get("content_type", "unknown"),
        note.get("title", ""),
        note.get("description", ""),
        note.get("source_url", ""),
        note.get("published_at"),
        json.dumps(note.get("metrics", {}), ensure_ascii=False),
        json.dumps(note.get("raw", {}), ensure_ascii=False),
    )


def store_xhs_rows(project: int, notes) -> int:
    rows = [_normalized_to_row(note) if isinstance(note, dict) else note for note in notes]
    with connect() as db:
        if not db.execute(
            "SELECT id FROM research_projects WHERE id=?", (project,)
        ).fetchone():
            raise HTTPException(404, "请先创建或选择项目")
        db.execute(
            """CREATE TABLE IF NOT EXISTS note_projects(
                project INTEGER, item INTEGER, PRIMARY KEY(project,item))"""
        )
        for row in rows:
            db.execute(
                """INSERT INTO content_items(platform_key, external_id, content_type,
                    title, description, source_url, published_at, metrics_json, raw_json)
                    VALUES ('xiaohongshu',?,?,?,?,?,?,?,?)
                    ON CONFLICT(platform_key,external_id) DO UPDATE SET
                    content_type=excluded.content_type,title=excluded.title,
                    description=excluded.description,source_url=excluded.source_url,
                    published_at=excluded.published_at, metrics_json=excluded.metrics_json,
                    raw_json=excluded.raw_json,last_seen_at=CURRENT_TIMESTAMP""",
                row,
            )
            db.execute(
                """INSERT OR IGNORE INTO note_projects SELECT ?,id FROM content_items
                    WHERE platform_key='xiaohongshu' AND external_id=?""",
                (project, row[0]),
            )
    return len(rows)


def import_xhs_notes(project: int, data: bytes) -> int:
    return store_xhs_rows(project, parse_xhs_workbook(data))


def find_xhs_notes(
    project: int, query: str = "", sort: str = "导入", kind: str = "", page: int = 1
):
    with connect() as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='note_projects'"
        ).fetchone():
            return []
        rows = db.execute(
            """SELECT title,description,source_url,published_at,content_type,
                metrics_json,raw_json,last_seen_at FROM content_items
                JOIN note_projects ON item=id
                WHERE project=? AND platform_key='xiaohongshu' AND (?='' OR content_type=?)
                AND instr(lower(title||' '||description||' '||json_extract(raw_json,'$.昵称')
                    ||' '||json_extract(raw_json,'$.标签')),lower(?))>0
                ORDER BY json_extract(metrics_json,?) DESC,last_seen_at DESC,id DESC
                LIMIT 21 OFFSET ?""",
            (project, kind, kind, query.strip(), "$." + sort, (page - 1) * 20),
        ).fetchall()
    return [dict(row) for row in rows]
