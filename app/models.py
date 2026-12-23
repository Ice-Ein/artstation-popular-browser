"""数据模型、字段解析与展示格式化。"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Optional

from .config import MIN_YEAR

UNKNOWN = "未知"


# ---------------------------------------------------------------------------
# 时间范围
# ---------------------------------------------------------------------------
def _utc_ts(year: int, month: int, day: int) -> int:
    return int(datetime(year, month, day, tzinfo=timezone.utc).timestamp())


def search_date_range(year: Optional[int], current_year: Optional[int] = None) -> list[int]:
    """返回搜索接口 published_at date_range 使用的 Unix 秒时间戳。

    接口按 UTC 时间戳过滤，而作品的 published_at 使用作者本地时区。
    因此前后各留一天缓冲，抓取后再按 published_at 的年份精确过滤。
    """
    if year is None:
        now_year = current_year or datetime.now().year
        return [_utc_ts(MIN_YEAR, 1, 1), _utc_ts(now_year + 1, 1, 2)]
    return [_utc_ts(year - 1, 12, 31), _utc_ts(year + 1, 1, 2)]


def year_options(current_year: Optional[int] = None) -> list[tuple[str, str]]:
    """年份下拉选项：[(显示文本, year_key)]，默认当前年度在最前。"""
    now_year = current_year or datetime.now().year
    options = [(f"{y} 年" + ("（当前）" if y == now_year else ""), str(y)) for y in range(now_year, MIN_YEAR - 1, -1)]
    options.append(("全部年份", "all"))
    return options


def year_key_to_int(year_key: str) -> Optional[int]:
    if year_key == "all":
        return None
    return int(year_key)


# ---------------------------------------------------------------------------
# 格式化
# ---------------------------------------------------------------------------
def fmt_count(value: Optional[int]) -> str:
    if value is None:
        return UNKNOWN
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return UNKNOWN


def fmt_date(published_at: Optional[str]) -> str:
    """从 ISO 时间字符串中取日期部分（保留作者本地日期）。"""
    if not published_at:
        return UNKNOWN
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", str(published_at))
    return m.group(1) if m else UNKNOWN


def published_year(published_at: Optional[str]) -> Optional[int]:
    if not published_at:
        return None
    m = re.match(r"^(\d{4})", str(published_at))
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------
@dataclass
class Project:
    id: int
    hash_id: str
    title: str = UNKNOWN
    url: str = ""
    cover_url: str = ""
    author_name: str = UNKNOWN
    author_username: str = ""
    author_avatar_url: str = ""
    likes_count: Optional[int] = None
    views_count: Optional[int] = None
    published_at: Optional[str] = None
    description_html: str = ""
    tags: list[str] = field(default_factory=list)
    software: list[str] = field(default_factory=list)
    assets: list[dict[str, Any]] = field(default_factory=list)
    detail_loaded: bool = False
    fetched_at: float = 0.0

    @property
    def published_year(self) -> Optional[int]:
        return published_year(self.published_at)

    @property
    def published_date(self) -> str:
        return fmt_date(self.published_at)

    @property
    def original_url(self) -> str:
        return self.url or f"https://www.artstation.com/artwork/{self.hash_id}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return html.unescape(str(value)).strip()


def parse_search_item(raw: dict[str, Any]) -> Project:
    """把搜索接口返回的条目转为 Project（此时没有点赞数、发布时间等详情）。"""
    user = raw.get("user") or {}
    cover = raw.get("smaller_square_cover_url") or raw.get("cover_url") or ""
    if not cover:
        cover = ((raw.get("cover") or {}).get("smaller_square_image_url")) or ""
    username = _clean_text(user.get("username"))
    full_name = _clean_text(user.get("full_name")) or username or UNKNOWN
    return Project(
        id=int(raw.get("id") or 0),
        hash_id=str(raw.get("hash_id") or ""),
        title=_clean_text(raw.get("title")) or UNKNOWN,
        url=str(raw.get("url") or ""),
        cover_url=str(cover),
        author_name=full_name,
        author_username=username,
        author_avatar_url=str(user.get("medium_avatar_url") or ""),
    )


def _extract_image_assets(raw_assets: Any) -> list[dict[str, Any]]:
    """只保留公开的图片资源，按原顺序返回。"""
    result: list[dict[str, Any]] = []
    if not isinstance(raw_assets, list):
        return result
    non_image_types = {"video", "video_clip", "pano", "marmoset", "sketchfab", "twinmotion"}
    for index, asset in enumerate(raw_assets):
        if not isinstance(asset, dict):
            continue
        asset_type = str(asset.get("asset_type") or "image").lower()
        image_url = asset.get("image_url") or ""
        has_image = bool(asset.get("has_image"))
        if not image_url or asset_type in non_image_types:
            continue
        if asset_type != "image" and not has_image:
            continue
        if asset.get("player_embedded") and not has_image:
            continue
        try:
            position = int(asset.get("position", index))
        except (TypeError, ValueError):
            position = index
        result.append(
            {
                "id": asset.get("id"),
                "url": str(image_url),
                "width": int(asset.get("width") or 0),
                "height": int(asset.get("height") or 0),
                "title": _clean_text(asset.get("title")),
                "position": position,
            }
        )
    result.sort(key=lambda a: a["position"])
    return result


def _int_or_none(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_project_detail(raw: dict[str, Any], fallback: Optional[Project] = None) -> Project:
    """把 /projects/{hash_id}.json 的详情与搜索条目合并。"""
    user = raw.get("user") or {}
    base = fallback or parse_search_item(raw)
    username = _clean_text(user.get("username")) or base.author_username
    full_name = _clean_text(user.get("full_name")) or base.author_name or username or UNKNOWN
    title = _clean_text(raw.get("title")) or base.title or UNKNOWN
    cover_url = base.cover_url or str(raw.get("cover_url") or "")
    tags = [_clean_text(t) for t in (raw.get("tags") or []) if _clean_text(t)]
    software = []
    for item in raw.get("software_items") or []:
        if isinstance(item, dict):
            name = _clean_text(item.get("name"))
        else:
            name = _clean_text(item)
        if name and name not in software:
            software.append(name)
    description = raw.get("description") or raw.get("description_html") or ""
    if not isinstance(description, str):
        description = str(description)
    published = raw.get("published_at") or raw.get("created_at")
    return Project(
        id=int(raw.get("id") or base.id or 0),
        hash_id=str(raw.get("hash_id") or base.hash_id or ""),
        title=title,
        url=str(raw.get("permalink") or base.url or f"https://www.artstation.com/artwork/{base.hash_id}"),
        cover_url=cover_url,
        author_name=full_name,
        author_username=username,
        author_avatar_url=str(user.get("medium_avatar_url") or base.author_avatar_url or ""),
        likes_count=_int_or_none(raw.get("likes_count")),
        views_count=_int_or_none(raw.get("views_count")),
        published_at=str(published) if published else None,
        description_html=description,
        tags=tags,
        software=software,
        assets=_extract_image_assets(raw.get("assets")),
        detail_loaded=True,
        fetched_at=float(base.fetched_at or 0.0),
    )


def parse_user_status(data: Any) -> dict[str, Any]:
    """解析 /api/v2/auth/user_data.json。当前站点用 id 是否存在判断是否登录。"""
    if not isinstance(data, dict):
        return {"logged_in": False, "id": None, "username": "", "full_name": "", "display_name": ""}
    user = data.get("user") if isinstance(data.get("user"), dict) else data
    uid = user.get("id") or data.get("id") or user.get("user_id") or data.get("user_id")
    username = _clean_text(user.get("username") or data.get("username"))
    full_name = _clean_text(user.get("full_name") or data.get("full_name")) or username
    if not uid:
        return {"logged_in": False, "id": None, "username": username, "full_name": full_name, "display_name": ""}
    return {
        "logged_in": True,
        "id": uid,
        "username": username,
        "full_name": full_name,
        "display_name": full_name or username or "已登录用户",
    }


# ---------------------------------------------------------------------------
# 作品介绍 HTML 清理（用于 QTextBrowser）
# ---------------------------------------------------------------------------
_ALLOWED_TAGS = {
    "p", "br", "a", "b", "strong", "i", "em", "u", "ul", "ol", "li",
    "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "code", "hr", "span", "div",
}
_DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "embed", "svg", "canvas", "noscript"}


class _SafeDescriptionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._drop_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT_TAGS:
            self._drop_depth += 1
            return
        if self._drop_depth:
            return
        if tag == "img":
            return
        if tag in ("br", "hr"):
            self.parts.append(f"<{tag}>")
            return
        if tag not in _ALLOWED_TAGS:
            return
        if tag == "a":
            href = ""
            for key, value in attrs:
                if key.lower() == "href" and value:
                    href = value.strip()
                    break
            if href.lower().startswith(("http://", "https://", "mailto:")):
                self.parts.append(f'<a href="{html.escape(href, quote=True)}">')
            else:
                self.parts.append("<span>")
            return
        self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT_TAGS:
            self._drop_depth = max(0, self._drop_depth - 1)
            return
        if self._drop_depth:
            return
        if tag == "a":
            self.parts.append("</a>")
        elif tag in _ALLOWED_TAGS and tag not in ("br", "hr"):
            self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self._drop_depth:
            self.parts.append(html.escape(data))


def sanitize_description_html(raw_html: str) -> str:
    """清理作品介绍 HTML：移除图片、脚本、样式与未知标签，保留段落和链接。"""
    if not raw_html:
        return ""
    parser = _SafeDescriptionParser()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:
        return "<p>" + html.escape(re.sub(r"<[^>]+>", " ", raw_html)) + "</p>"
    cleaned = "".join(parser.parts).strip()
    # 去掉空的 span 包装与仅含空白的段落
    cleaned = cleaned.replace("<span></span>", "")
    if not re.sub(r"<[^>]+>", "", cleaned).strip() and "<img" not in raw_html:
        return ""
    return cleaned


def plain_text_from_html(raw_html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(raw_html or ""))).strip()
