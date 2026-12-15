"""Optional runtime bridge to a separately checked-out Spider_XHS project.

The upstream project is deliberately not vendored.  Set SPIDER_XHS_PATH to its
local checkout and XHS_COOKIES in the process environment when online search is
needed.  Neither value is persisted by this project.
"""

import importlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional, Tuple


class XhsAdapterError(RuntimeError):
    """A configuration or upstream response error safe to show to the user."""


def _load_upstream() -> Tuple[Any, Any]:
    checkout = os.environ.get("SPIDER_XHS_PATH", "").strip()
    if not checkout:
        raise XhsAdapterError(
            "在线搜索未配置。请设置 SPIDER_XHS_PATH 指向 Spider_XHS，"
            "并在运行环境中设置 XHS_COOKIES。"
        )
    path = Path(checkout).expanduser().resolve()
    if not path.is_dir() or not (path / "apis").is_dir():
        raise XhsAdapterError("SPIDER_XHS_PATH 不是有效的 Spider_XHS 项目目录。")
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    try:
        api_module = importlib.import_module("apis.xhs_pc_apis")
        auth_module = importlib.import_module("xhs_utils.xhs_pc")
        return api_module.XHS_Apis, auth_module.XHSPcAuth
    except (ImportError, AttributeError) as exc:
        raise XhsAdapterError(
            "无法加载 Spider_XHS 依赖，请先按其 requirements.txt 安装依赖。"
        ) from exc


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
        return int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def normalize_search_item(item: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Convert a Spider_XHS search card to the platform's common note shape."""
    card = item.get("note_card") or item
    external_id = str(item.get("id") or card.get("note_id") or "").strip()
    if not external_id:
        return None
    user = card.get("user") or {}
    interaction = card.get("interact_info") or {}
    tags = []
    for tag in card.get("tag_list") or []:
        if isinstance(tag, dict) and tag.get("name"):
            tags.append(str(tag["name"]))
    note_type = "图集" if card.get("type") == "normal" else "视频"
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


def search_notes(query: str, limit: int, sort: int = 0, note_type: int = 0) -> List[dict[str, Any]]:
    """Search through Spider_XHS using credentials supplied only at runtime."""
    cookies = os.environ.get("XHS_COOKIES", "").strip()
    if not cookies:
        raise XhsAdapterError("在线搜索未配置 XHS_COOKIES。请将 Cookie 放在本地环境变量中。")
    api_class, auth_class = _load_upstream()
    try:
        auth = auth_class.from_cookie(cookies)
        api = api_class(auth).bootstrap()
        success, message, items = api.search_some_note(
            query, limit, sort_type_choice=sort, note_type=note_type
        )
    except XhsAdapterError:
        raise
    except Exception as exc:
        raise XhsAdapterError("Spider_XHS 请求失败，请检查登录态、网络和上游依赖。") from exc
    if not success:
        raise XhsAdapterError(f"Spider_XHS 返回失败：{message or '未知错误'}")
    return [normalized for item in items if (normalized := normalize_search_item(item))]
