"""Optional process bridge to a separately installed Spider_XHS checkout.

The upstream project is deliberately not vendored. Online search runs in the
upstream project's own Python environment so it can use its current Python and
Node.js requirements without changing this application's runtime.
"""

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


BRIDGE_FILE = Path(__file__).with_name("xhs_bridge.py")
NOTE_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,80}")


class XhsAdapterError(RuntimeError):
    """A configuration or upstream response error safe to show to the user."""


def _runtime_configuration() -> tuple[Path, Path]:
    checkout = os.environ.get("SPIDER_XHS_PATH", "").strip()
    if not checkout:
        raise XhsAdapterError(
            "在线搜索尚未配置。请在本机设置 SPIDER_XHS_PATH、"
            "SPIDER_XHS_PYTHON 和 XHS_COOKIES。"
        )
    path = Path(checkout).expanduser().resolve()
    if not path.is_dir() or not (path / "apis" / "xhs_pc_apis.py").is_file():
        raise XhsAdapterError("SPIDER_XHS_PATH 不是有效的 Spider_XHS 项目目录。")
    interpreter = os.environ.get("SPIDER_XHS_PYTHON", "").strip()
    if not interpreter:
        raise XhsAdapterError(
            "请设置 SPIDER_XHS_PYTHON，指向 Spider_XHS 的 Python 3.10+ 虚拟环境。"
        )
    python = Path(interpreter).expanduser().resolve()
    if not python.is_file():
        raise XhsAdapterError("SPIDER_XHS_PYTHON 指向的解释器不存在。")
    return path, python


def online_search_configured() -> bool:
    """Return readiness without exposing local paths or secret values."""
    try:
        _runtime_configuration()
    except XhsAdapterError:
        return False
    return bool(os.environ.get("XHS_COOKIES", "").strip())


def _published_at(value: Any) -> Optional[str]:
    if value in (None, ""):
        return None
    try:
        timestamp = float(value)
        if timestamp > 100_000_000_000:
            timestamp /= 1000
        return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return str(value)


def _integer(value: Any) -> Optional[int]:
    try:
        if value is None or value == "":
            return None
        parsed = int(str(value).replace(",", ""))
        return parsed if parsed >= 0 else None
    except (TypeError, ValueError):
        return None


def normalize_search_item(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Convert a Spider_XHS search card to the platform's common note shape."""
    if not isinstance(item, dict):
        return None
    card = item.get("note_card") or item
    if not isinstance(card, dict):
        return None
    external_id = str(item.get("id") or card.get("note_id") or "").strip()
    if not NOTE_ID_PATTERN.fullmatch(external_id):
        return None
    user = card.get("user") or {}
    interaction = card.get("interact_info") or {}
    if not isinstance(user, dict):
        user = {}
    if not isinstance(interaction, dict):
        interaction = {}
    tags = []
    tag_list = card.get("tag_list") or []
    if not isinstance(tag_list, (list, tuple)):
        tag_list = []
    for tag in tag_list:
        if isinstance(tag, dict) and tag.get("name"):
            tags.append(str(tag["name"]))
    note_type = {"normal": "图集", "video": "视频"}.get(
        str(card.get("type") or "").lower(), "未知"
    )
    return {
        "external_id": external_id,
        "content_type": note_type,
        "title": str(card.get("display_title") or card.get("title") or "无标题"),
        "description": str(card.get("desc") or ""),
        "source_url": f"https://www.xiaohongshu.com/explore/{external_id}",
        "published_at": _published_at(card.get("time")),
        "metrics": {
            "点赞": _integer(interaction.get("liked_count")),
            "收藏": _integer(interaction.get("collected_count")),
            "评论": _integer(interaction.get("comment_count")),
            "分享": _integer(interaction.get("share_count")),
        },
        "raw": {
            "昵称": str(user.get("nickname") or ""),
            "标签": tags,
            "用户id": str(user.get("user_id") or ""),
        },
    }


def search_notes(query: str, limit: int, sort: int = 0, note_type: int = 0) -> List[Dict[str, Any]]:
    """Search through Spider_XHS using credentials supplied only at runtime."""
    cookies = os.environ.get("XHS_COOKIES", "").strip()
    if not cookies:
        raise XhsAdapterError("在线搜索未配置 XHS_COOKIES。请将 Cookie 放在本地环境变量中。")
    checkout, python = _runtime_configuration()
    child_env = os.environ.copy()
    child_env["SPIDER_XHS_PATH"] = str(checkout)
    payload = json.dumps(
        {"query": query, "limit": limit, "sort": sort, "note_type": note_type},
        ensure_ascii=False,
    )
    try:
        result = subprocess.run(
            [str(python), str(BRIDGE_FILE)],
            cwd=str(checkout),
            env=child_env,
            input=payload,
            text=True,
            capture_output=True,
            timeout=150,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise XhsAdapterError("Spider_XHS 搜索超时，请稍后重试。") from exc
    except OSError as exc:
        raise XhsAdapterError("无法启动 Spider_XHS Python 环境，请检查本机配置。") from exc
    if result.returncode != 0:
        raise XhsAdapterError(
            "Spider_XHS 搜索失败，请检查 Cookie 登录状态、依赖安装和 Node.js 20+。"
        )
    try:
        response = json.loads(result.stdout.strip().splitlines()[-1])
        if not response.get("ok") or not isinstance(response.get("notes"), list):
            raise ValueError
    except (IndexError, json.JSONDecodeError, AttributeError, ValueError) as exc:
        raise XhsAdapterError("Spider_XHS 返回的数据无法识别，请检查上游版本。") from exc
    return response["notes"]
