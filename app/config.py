"""应用配置与路径常量。"""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "ArtStation 热门作品"
APP_VERSION = "0.1.0"

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
IMAGE_CACHE_DIR = CACHE_DIR / "images"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = CACHE_DIR / "artstation_cache.sqlite3"
SETTINGS_PATH = DATA_DIR / "settings.json"

BASE_URL = "https://www.artstation.com"
HOME_URL = BASE_URL + "/"
LOGIN_URL = BASE_URL + "/users/sign_in"

# 每个作品批次的大小。ArtStation 搜索接口单页允许 3..75 条。
PAGE_SIZE = 24

# 请求间隔（秒）。搜索请求更慢，详情请求逐条间隔，避免高频访问。
SEARCH_MIN_INTERVAL = 2.0
DETAIL_MIN_INTERVAL = 0.45
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0"
)

# 缓存有效期
SEARCH_CACHE_TTL_SECONDS = 6 * 3600
DETAIL_CACHE_TTL_SECONDS = 24 * 3600

# ArtStation 搜索接口的硬限制：page * per_page <= 10000。
# 这是外部接口限制，不是本工具人为设置的作品数量上限。
API_MAX_PAGE_PRODUCT = 10_000

MIN_YEAR = 2000
DEFAULT_BROWSER_CHANNEL = os.environ.get("ARTSTATION_BROWSER", "msedge").strip() or "msedge"

# 默认让工具专用 Edge 在后台隐藏运行（不弹出窗口）；需要调试时可设环境变量 ARTSTATION_SHOW_BROWSER=1 强制显示窗口。
SHOW_BROWSER_WINDOW = os.environ.get("ARTSTATION_SHOW_BROWSER", "").strip().lower() in ("1", "true", "yes", "on")
HIDE_BROWSER_WINDOW = not SHOW_BROWSER_WINDOW


def profile_dir_for(channel: str, root: Path | None = None) -> Path:
    """应用专用浏览器配置目录（不复用系统 Edge 配置）。"""
    return (root or DATA_DIR) / f"{channel}_profile"


def image_cache_path(url: str, cache_dir: Path | None = None) -> Path:
    """按 URL 的 SHA-1 生成图片缓存文件路径。"""
    import hashlib

    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return (cache_dir or IMAGE_CACHE_DIR) / f"{digest}.img"
