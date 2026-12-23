"""封面图片下载与磁盘缓存（Qt 线程池）。"""
from __future__ import annotations

import logging
import time
from collections import OrderedDict
from pathlib import Path
from typing import Optional

import requests
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QPixmap

from .config import IMAGE_CACHE_DIR, USER_AGENT, image_cache_path

log = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": USER_AGENT,
    "Referer": "https://www.artstation.com/",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}


class _TaskSignals(QObject):
    done = Signal(str, str, str)  # url, path, error


class _CoverTask(QRunnable):
    def __init__(self, url: str, path: Path, signals: _TaskSignals) -> None:
        super().__init__()
        self.url = url
        self.path = path
        self.signals = signals

    def run(self) -> None:  # noqa: D401
        try:
            resp = requests.get(self.url, headers=_HEADERS, timeout=25)
            content_type = (resp.headers.get("content-type") or "").lower()
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            if not content_type.startswith("image/") or len(resp.content) < 200:
                raise RuntimeError("返回内容不是有效图片")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_bytes(resp.content)
            tmp.replace(self.path)
            self.signals.done.emit(self.url, str(self.path), "")
        except Exception as exc:
            self.signals.done.emit(self.url, "", str(exc))


class ImageLoader(QObject):
    """封面图加载器：先查内存/磁盘缓存，未命中时最多 4 个并发下载。"""

    cover_ready = Signal(str, object)  # url, QPixmap | None

    def __init__(self, parent=None, cache_dir: Path | str = IMAGE_CACHE_DIR, max_memory: int = 240) -> None:
        super().__init__(parent)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._signals = _TaskSignals()
        self._signals.done.connect(self._on_done)
        self._memory: "OrderedDict[str, QPixmap]" = OrderedDict()
        self._max_memory = max_memory
        self._in_flight: set[str] = set()
        self._failed_at: dict[str, float] = {}

    def path_for(self, url: str) -> Path:
        return image_cache_path(url, self.cache_dir)

    def _remember(self, url: str, pixmap: QPixmap) -> None:
        self._memory[url] = pixmap
        self._memory.move_to_end(url)
        while len(self._memory) > self._max_memory:
            self._memory.popitem(last=False)

    def load_cached(self, url: str) -> Optional[QPixmap]:
        if not url:
            return None
        if url in self._memory:
            self._memory.move_to_end(url)
            return self._memory[url]
        path = self.path_for(url)
        if path.exists() and path.stat().st_size > 100:
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                self._remember(url, pixmap)
                return pixmap
        return None

    def request_cover(self, url: str) -> None:
        if not url:
            return
        cached = self.load_cached(url)
        if cached is not None:
            self.cover_ready.emit(url, cached)
            return
        if url in self._in_flight:
            return
        failed_at = self._failed_at.get(url)
        if failed_at and time.time() - failed_at < 300:
            return
        self._in_flight.add(url)
        task = _CoverTask(url, self.path_for(url), self._signals)
        self._pool.start(task)

    def _on_done(self, url: str, path: str, error: str) -> None:
        self._in_flight.discard(url)
        if error or not path:
            self._failed_at[url] = time.time()
            log.warning("封面下载失败 %s: %s", url[:120], error)
            self.cover_ready.emit(url, None)
            return
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self._failed_at[url] = time.time()
            self.cover_ready.emit(url, None)
            return
        self._remember(url, pixmap)
        self.cover_ready.emit(url, pixmap)

    def shutdown(self) -> None:
        try:
            self._pool.clear()
            self._pool.waitForDone(2500)
        except Exception:
            pass
