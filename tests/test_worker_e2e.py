"""端到端验证 BrowserWorker：真实 Edge 会话 + 真实 ArtStation 接口。

运行方式（在项目根目录）：
    python tests/test_worker_e2e.py            # 使用真实 data/ 目录与默认限速
    python tests/test_worker_e2e.py --fast     # 缩短限速，仅用于开发自测

验证内容：
1. Edge 持久化上下文启动、首页就绪、登录状态检测（游客或已登录均可）
2. 当前年度第 1 页：24 条真实作品，字段完整，点赞数严格降序
3. 第 2 页：跨页点赞数继续降序
4. 再次请求第 1 页：命中本地缓存（不重复请求搜索接口）
5. 详情图库：通过同源 iframe 捕获全部公开图片并写入磁盘缓存
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QTimer  # noqa: E402

from app.browser_worker import BrowserWorker  # noqa: E402
from app.config import image_cache_path  # noqa: E402
from app.models import UNKNOWN  # noqa: E402

YEAR = str(time.localtime().tm_year)


class Harness:
    def __init__(self, fast: bool) -> None:
        self.app = QCoreApplication(sys.argv)
        self.tmp = Path(tempfile.mkdtemp(prefix="as_e2e_"))
        self.worker = BrowserWorker(
            db_path=self.tmp / "cache.sqlite3",
            settings_path=self.tmp / "settings.json",
            search_interval=0.4 if fast else 2.0,
            detail_interval=0.15 if fast else 0.45,
        )
        self.events: list[tuple[str, dict]] = []
        self.stage = "boot"
        self.page1: list[dict] = []
        self.page2: list[dict] = []
        self.failures: list[str] = []
        self.gallery_payload: dict | None = None
        self.started = time.time()

        w = self.worker
        w.browser_ready.connect(lambda d: self.on_browser_ready(d))
        w.browser_failed.connect(lambda m: self.finish(False, f"browser_failed: {m}"))
        w.login_changed.connect(lambda d: self.record("login_changed", d))
        w.login_expired.connect(lambda d: self.record("login_expired", d))
        w.page_progress.connect(lambda d: self.record("page_progress", d, quiet=True))
        w.page_item.connect(lambda d: self.record("page_item", d, quiet=True))
        w.page_loaded.connect(lambda d: self.on_page_loaded(d))
        w.page_failed.connect(lambda d: self.on_page_failed(d))
        w.detail_ready.connect(lambda d: self.record("detail_ready", d))
        w.detail_failed.connect(lambda d: self.failures.append(f"detail_failed: {d}"))
        w.image_downloaded.connect(lambda d: self.record("image_downloaded", d))
        w.gallery_ready.connect(lambda d: self.on_gallery_ready(d))
        w.notice.connect(lambda d: self.record("notice", d))
        w.status.connect(lambda s: self.record("status", {"text": s}, quiet=True))

        self.timeout = QTimer()
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(lambda: self.finish(False, f"超时（阶段 {self.stage}）"))
        self.timeout.start(300_000)

    def record(self, name: str, data: dict, quiet: bool = False) -> None:
        self.events.append((name, data))
        if not quiet:
            print(f"  [{time.time() - self.started:6.1f}s] {name}: {str(data)[:220]}", flush=True)

    def start(self) -> None:
        self.worker.start()
        self.app.exec()

    def finish(self, ok: bool, message: str = "") -> None:
        self.timeout.stop()
        print(f"\n结果: {'通过' if ok else '失败'} {message}", flush=True)
        self.worker.stop()
        self.worker.wait(15000)
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.app.exit(0 if ok else 1)

    # ---------------------------------------------------------------- 步骤
    def on_browser_ready(self, d: dict) -> None:
        self.record("browser_ready", d)
        if d.get("blocked_kind"):
            self.finish(False, f"首页被人机验证拦截：{d.get('message')}")
            return
        self.stage = "page1"
        self.worker.submit_load(1, year_key=YEAR, page=1, per_page=24, refresh=False)

    def on_page_failed(self, d: dict) -> None:
        self.record("page_failed", d)
        self.finish(False, f"分页加载失败：{d.get('kind')} {d.get('message')}")

    def on_page_loaded(self, d: dict) -> None:
        items = d.get("items") or []
        summary = {k: v for k, v in d.items() if k != "items"}
        print(f"  [{time.time() - self.started:6.1f}s] page_loaded: {summary} items={len(items)}", flush=True)
        if d.get("load_id") == 1:
            self.page1 = items
            if not self.check_page(items, d, label="第 1 页"):
                return
            self.stage = "page2"
            self.worker.submit_load(2, year_key=YEAR, page=2, per_page=24, refresh=False)
        elif d.get("load_id") == 2:
            self.page2 = items
            if not self.check_page(items, d, label="第 2 页"):
                return
            last1 = self.page1[-1]["likes_count"]
            first2 = items[0]["likes_count"]
            print(f"  跨页点赞数：第 1 页末条 {last1} -> 第 2 页首条 {first2}", flush=True)
            if not (isinstance(last1, int) and isinstance(first2, int) and first2 <= last1):
                self.failures.append("跨页点赞数未保持降序")
            self.stage = "page1-cached"
            self.worker.submit_load(3, year_key=YEAR, page=1, per_page=24, refresh=False)
        elif d.get("load_id") == 3:
            if not d.get("from_cache"):
                self.failures.append("重复请求第 1 页未命中缓存")
            if len(items) != len(self.page1):
                self.failures.append("缓存页条目数与首次不一致")
            if d.get("elapsed", 99) > 5:
                self.failures.append(f"缓存命中耗时过长：{d.get('elapsed')}")
            self.stage = "gallery"
            target = None
            for p in self.page1:
                if p.get("assets"):
                    target = p
                    break
            if target is None:
                self.finish(False, "前 24 条作品均无图片资源")
                return
            print(f"  图库测试目标：{target['hash_id']} {target['title']} 图片数={len(target['assets'])}", flush=True)
            self.gallery_target = target
            self.worker.submit_low(
                "download_gallery",
                hash_id=target["hash_id"],
                artwork_url=target.get("url") or "",
                urls=[a["url"] for a in target["assets"]],
            )
        elif d.get("load_id") == 4:
            pass

    def check_page(self, items: list[dict], d: dict, label: str) -> bool:
        if not items:
            self.finish(False, f"{label}没有返回任何作品")
            return False
        likes = [p.get("likes_count") for p in items]
        print(f"  {label} 点赞序列: {likes}", flush=True)
        if any(not isinstance(x, int) for x in likes):
            self.failures.append(f"{label}存在非整型点赞数（应为未知或数字）")
        if likes != sorted(likes, reverse=True):
            self.failures.append(f"{label}点赞数未降序排列")
        for p in items:
            for key in ("id", "hash_id", "title", "author_name", "cover_url", "likes_count", "views_count", "published_at"):
                if key not in p:
                    self.failures.append(f"{label}字段缺失 {key}")
            if not str(p.get("published_at") or "").startswith(YEAR + "-"):
                self.failures.append(f"{label}出现非 {YEAR} 年作品：{p.get('hash_id')} {p.get('published_at')}")
            if not p.get("url"):
                self.failures.append(f"{label}缺少原作品链接：{p.get('hash_id')}")
            if not p.get("detail_loaded"):
                self.failures.append(f"{label}详情未加载：{p.get('hash_id')}")
        p0 = items[0]
        print(
            f"  首条: {p0['title']} | {p0['author_name']} | 赞 {p0['likes_count']} | 浏览 {p0['views_count']} | "
            f"发布 {p0['published_at']} | 软件 {p0['software']} | 标签 {p0['tags'][:5]} | 图片 {len(p0['assets'])} 张",
            flush=True,
        )
        desc = (p0.get("description_html") or "").strip()
        print(f"  首条介绍长度: {len(desc)} 字符；原文预览: {desc[:120]!r}", flush=True)
        if not desc:
            self.failures.append("首条作品介绍为空")
        if not p0.get("assets"):
            self.failures.append("首条作品无图片")
        unknown = [p for p in items if p.get("software") in ([], None)]
        print(f"  软件字段为空（界面显示“未知”）的作品数: {len(unknown)}", flush=True)
        return True

    def on_gallery_ready(self, d: dict) -> None:
        self.record("gallery_ready", {k: (v if k != "missing" else f"{len(v)} 张") for k, v in d.items()})
        if d.get("error_kind"):
            self.failures.append(f"图库下载出错：{d.get('error_kind')} {d.get('message')}")
        target = self.gallery_target
        urls = [a["url"] for a in target["assets"]]
        on_disk = sum(1 for u in urls if image_cache_path(u).exists() and image_cache_path(u).stat().st_size > 100)
        sizes = [image_cache_path(u).stat().st_size for u in urls if image_cache_path(u).exists()]
        print(f"  图库: 共 {len(urls)} 张，本次下载 {d.get('downloaded')}，缺失 {len(d.get('missing') or [])}，磁盘已缓存 {on_disk} 张", flush=True)
        if sizes:
            print(f"  图片大小: 最小 {min(sizes) // 1024} KB / 最大 {max(sizes) // 1024} KB", flush=True)
        if on_disk != len(urls):
            self.failures.append(f"图库未全部缓存：{on_disk}/{len(urls)}")

        self._gallery_seen = getattr(self, "_gallery_seen", 0) + 1
        if self._gallery_seen == 1:
            # 再次请求同一图库应直接命中磁盘缓存
            self.stage = "gallery-cached"
            self.worker.submit_low(
                "download_gallery",
                hash_id=target["hash_id"],
                artwork_url=target.get("url") or "",
                urls=urls,
            )
            return
        if d.get("downloaded") != 0 or d.get("cached") != len(urls) or d.get("missing"):
            self.failures.append(f"图库缓存复用之效异常：{d}")
        self.finish(not self.failures, "；".join(self.failures))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true")
    args = ap.parse_args()
    print(f"测试年度: {YEAR}", flush=True)
    Harness(args.fast).start()


if __name__ == "__main__":
    main()
