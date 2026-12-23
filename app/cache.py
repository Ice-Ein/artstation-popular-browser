"""本地 SQLite 缓存：作品详情与搜索分页结果。"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

from .config import DB_PATH, DETAIL_CACHE_TTL_SECONDS, SEARCH_CACHE_TTL_SECONDS
from .models import Project


class Cache:
    """只保存公开作品数据，不保存任何账号密码或登录凭证。"""

    def __init__(self, db_path: Path | str = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY,
                hash_id TEXT NOT NULL,
                data TEXT NOT NULL,
                fetched_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS search_pages (
                year_key TEXT NOT NULL,
                page INTEGER NOT NULL,
                per_page INTEGER NOT NULL,
                total_count INTEGER,
                items TEXT NOT NULL,
                fetched_at REAL NOT NULL,
                PRIMARY KEY (year_key, page, per_page)
            );
            CREATE INDEX IF NOT EXISTS idx_projects_hash ON projects(hash_id);
            """
        )
        self._conn.commit()

    # ------------------------------------------------------------------ 作品
    def get_project(self, project_id: int, max_age: Optional[float] = DETAIL_CACHE_TTL_SECONDS) -> Optional[Project]:
        row = self._conn.execute(
            "SELECT data, fetched_at FROM projects WHERE id = ?", (int(project_id),)
        ).fetchone()
        if not row:
            return None
        data, fetched_at = row
        if max_age is not None and (time.time() - float(fetched_at)) > max_age:
            return None
        try:
            project = Project.from_dict(json.loads(data))
            if not project.detail_loaded:
                return None
            return project
        except Exception:
            return None

    def save_project(self, project: Project) -> None:
        now = time.time()
        project.fetched_at = now
        self._conn.execute(
            """
            INSERT INTO projects (id, hash_id, data, fetched_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                hash_id = excluded.hash_id,
                data = excluded.data,
                fetched_at = excluded.fetched_at
            """,
            (int(project.id), project.hash_id, json.dumps(project.to_dict(), ensure_ascii=False), now),
        )
        self._conn.commit()

    # ------------------------------------------------------------------ 搜索页
    def get_search_page(
        self,
        year_key: str,
        page: int,
        per_page: int,
        max_age: Optional[float] = SEARCH_CACHE_TTL_SECONDS,
    ) -> Optional[dict[str, Any]]:
        row = self._conn.execute(
            "SELECT total_count, items, fetched_at FROM search_pages WHERE year_key=? AND page=? AND per_page=?",
            (year_key, int(page), int(per_page)),
        ).fetchone()
        if not row:
            return None
        total_count, items, fetched_at = row
        if max_age is not None and (time.time() - float(fetched_at)) > max_age:
            return None
        try:
            data = json.loads(items)
        except Exception:
            return None
        return {"total_count": total_count, "items": data, "fetched_at": float(fetched_at)}

    def save_search_page(
        self,
        year_key: str,
        page: int,
        per_page: int,
        total_count: Optional[int],
        items: list[dict[str, Any]],
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO search_pages (year_key, page, per_page, total_count, items, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(year_key, page, per_page) DO UPDATE SET
                total_count = excluded.total_count,
                items = excluded.items,
                fetched_at = excluded.fetched_at
            """,
            (
                year_key,
                int(page),
                int(per_page),
                int(total_count) if total_count is not None else None,
                json.dumps(items, ensure_ascii=False),
                time.time(),
            ),
        )
        self._conn.commit()

    def clear_search_pages(self, year_key: Optional[str] = None) -> None:
        if year_key is None:
            self._conn.execute("DELETE FROM search_pages")
        else:
            self._conn.execute("DELETE FROM search_pages WHERE year_key = ?", (year_key,))
        self._conn.commit()

    # ------------------------------------------------------------------ 统计
    def stats(self) -> dict[str, int]:
        projects = self._conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        pages = self._conn.execute("SELECT COUNT(*) FROM search_pages").fetchone()[0]
        return {"projects": int(projects), "search_pages": int(pages)}

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
