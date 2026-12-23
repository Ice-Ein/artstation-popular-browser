"""Edge 浏览器工作线程：登录会话、ArtStation 搜索/详情接口、图库图片抓取。

所有 Playwright 调用都在这个 QThread 内完成，UI 线程只通过信号/任务队列交互。
"""
from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QThread, Signal
from playwright.sync_api import sync_playwright

from . import window_control
from .cache import Cache
from .config import (
    API_MAX_PAGE_PRODUCT,
    BASE_URL,
    DATA_DIR,
    DB_PATH,
    DETAIL_CACHE_TTL_SECONDS,
    DETAIL_MIN_INTERVAL,
    HIDE_BROWSER_WINDOW,
    HOME_URL,
    IMAGE_CACHE_DIR,
    LOGIN_URL,
    SEARCH_CACHE_TTL_SECONDS,
    SEARCH_MIN_INTERVAL,
    SETTINGS_PATH,
    image_cache_path,
    profile_dir_for,
)
from .models import (
    Project,
    parse_project_detail,
    parse_search_item,
    parse_user_status,
    search_date_range,
    year_key_to_int,
)

log = logging.getLogger(__name__)


class ApiError(Exception):
    """统一的接口/浏览器错误，kind 用于 UI 决定提示方式。"""

    def __init__(self, kind: str, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


CHALLENGE_MARKERS = (
    "just a moment",
    "cf-chl",
    "challenge-platform",
    "cf-mitigated",
    "attention required",
    "verify you are human",
    "checking your browser",
    "challenge validation",
    # Cloudflare 新版托管验证页（“One more step / Please complete a security check to continue”）
    "one more step",
    "complete a security check",
    "security check to continue",
    "cf-turnstile",
)


def _looks_like_challenge(text: str) -> bool:
    lower = (text or "").lower()
    return any(marker in lower for marker in CHALLENGE_MARKERS)


class BrowserWorker(QThread):
    # 浏览器生命周期
    browser_ready = Signal(dict)       # {browser, profile, blocked_kind, message}
    browser_failed = Signal(str)

    # 登录状态
    login_changed = Signal(dict)       # parse_user_status 的结果
    login_expired = Signal(dict)       # {message, previous}
    login_action = Signal(dict)        # {action, ok, message, status?}

    # 分页加载
    page_progress = Signal(dict)       # {load_id, phase, done, total, message}
    page_item = Signal(dict)           # {load_id, project}
    page_loaded = Signal(dict)         # 完整结果
    page_failed = Signal(dict)         # {load_id, kind, message, status, partial}

    # 详情与图片
    detail_ready = Signal(dict)        # {project}
    detail_failed = Signal(dict)       # {hash_id, kind, message}
    image_downloaded = Signal(dict)    # {url, path, ok, hash_id}
    gallery_progress = Signal(dict)    # {hash_id, done, total}
    gallery_ready = Signal(dict)       # {hash_id, downloaded, missing, total, cached, error_kind}

    # 通用
    notice = Signal(dict)              # {kind, message}
    status = Signal(str)

    def __init__(
        self,
        parent=None,
        *,
        channel: str = "msedge",
        db_path: Path | str = DB_PATH,
        settings_path: Path | str = SETTINGS_PATH,
        search_interval: float = SEARCH_MIN_INTERVAL,
        detail_interval: float = DETAIL_MIN_INTERVAL,
        page_size: int = 24,
        hidden_window: bool = HIDE_BROWSER_WINDOW,
        profile_root: Path | str | None = None,
        login_timeout: float = 240.0,
    ) -> None:
        super().__init__(parent)
        self.channel = channel
        self.db_path = Path(db_path)
        self.settings_path = Path(settings_path)
        self.search_interval = float(search_interval)
        self.detail_interval = float(detail_interval)
        self.page_size = int(page_size)
        # 后台隐藏运行：Edge 窗口创建在屏幕外并隐藏，正常浏览时用户看不到任何 Edge 窗口；
        # 只在需要人工操作（人机验证、登录验证码、手动登录页）时自动恢复并置前。
        self.hidden_window = bool(hidden_window)
        self.profile_root = Path(profile_root) if profile_root else None
        self.login_timeout = float(login_timeout)

        self._high: "queue.Queue[Optional[tuple[str, dict[str, Any]]]]" = queue.Queue()
        self._low: "queue.Queue[Optional[tuple[str, dict[str, Any]]]]" = queue.Queue()
        self._stop_event = threading.Event()
        self._active_load_id: Optional[int] = None
        self._lock = threading.Lock()

        self._pw = None
        self._context = None
        self._page = None
        self._cdp = None
        self._login_page = None
        self._cache: Optional[Cache] = None
        self._settings: dict[str, Any] = {}
        self._public_token: Optional[str] = None
        self._last_search_start = 0.0
        self._last_detail_start = 0.0
        self._was_logged_in = False
        self._expired_notified = False
        self._current_channel = channel
        self._profile_dir = profile_dir_for(channel, self.profile_root)
        self._last_nav_error = ""
        self._hwnd: Optional[int] = None
        self._window_hidden = False
        self._clean_login_proc: Optional[subprocess.Popen] = None
        self._clean_login_finish = threading.Event()

    # ------------------------------------------------------------------ 队列
    def submit(self, kind: str, **payload: Any) -> None:
        self._high.put((kind, payload))

    def submit_low(self, kind: str, **payload: Any) -> None:
        self._low.put((kind, payload))

    def submit_load(self, load_id: int, **payload: Any) -> None:
        """提交分页加载任务，并让此前尚未完成的分页任务失效。"""
        with self._lock:
            self._active_load_id = int(load_id)
        self._high.put(("load_page", {"load_id": int(load_id), **payload}))

    def stop(self) -> None:
        self._stop_event.set()
        self._high.put(None)
        self._low.put(None)

    def request_finish_clean_login(self) -> None:
        """界面线程调用：通知“普通 Edge 窗口登录”任务结束等待，关闭登录窗口并检测登录状态。"""
        self._clean_login_finish.set()

    def _is_active_load(self, load_id: int) -> bool:
        with self._lock:
            return self._active_load_id == load_id

    # ------------------------------------------------------------------ 设置
    def _read_settings(self) -> dict[str, Any]:
        try:
            if self.settings_path.exists():
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except Exception:
            log.warning("读取设置失败", exc_info=True)
        return {}

    def _write_settings(self) -> None:
        try:
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.settings_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._settings, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.settings_path)
        except Exception:
            log.warning("写入设置失败", exc_info=True)

    # ------------------------------------------------------------------ 线程入口
    def run(self) -> None:  # noqa: C901
        try:
            self._cache = Cache(self.db_path)
            self._settings = self._read_settings()
            blocked_kind = None
            blocked_message = ""
            try:
                ready = self._launch_browser()
            except Exception as exc:
                log.error("启动浏览器失败: %s", exc, exc_info=True)
                self.browser_failed.emit(str(exc))
                return
            blocked_kind = None
            blocked_message = ""
            if not ready:
                blocked_kind, blocked_message = self._not_ready_info()
            self.browser_ready.emit(
                {
                    "browser": "Microsoft Edge" if self._current_channel == "msedge" else "Google Chrome（备用）",
                    "channel": self._current_channel,
                    "profile": str(self._profile_dir),
                    "blocked_kind": blocked_kind,
                    "message": blocked_message,
                }
            )
            if ready:
                try:
                    self._check_login_internal(initial=True, emit=True)
                except ApiError as exc:
                    log.warning("初始登录状态检测失败: %s", exc.message)
            self._loop()
        except Exception as exc:  # pragma: no cover - 兜底保护
            log.error("工作线程异常: %s", exc, exc_info=True)
            self.browser_failed.emit(f"工作线程异常：{exc}")
        finally:
            self._cleanup()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            job: Optional[tuple[str, dict[str, Any]]] = None
            try:
                job = self._high.get_nowait()
            except queue.Empty:
                try:
                    job = self._low.get(timeout=0.15)
                except queue.Empty:
                    continue
            if job is None:
                break
            kind, payload = job
            if kind == "load_page" and not self._is_active_load(int(payload.get("load_id", -1))):
                # 已被更新的分页请求取代
                continue
            try:
                self._dispatch(kind, payload)
            except ApiError as exc:
                self._handle_api_error(kind, payload, exc)
            except Exception as exc:  # pragma: no cover - 兜底保护
                log.error("处理任务 %s 失败: %s", kind, exc, exc_info=True)
                self._handle_unexpected_error(kind, payload, exc)

    def _dispatch(self, kind: str, payload: dict[str, Any]) -> None:
        if kind == "load_page":
            self._job_load_page(payload)
        elif kind == "check_login":
            self._job_check_login(payload)
        elif kind in ("open_login", "reload_login"):
            self._job_open_login(payload)
        elif kind == "password_login":
            self._job_password_login(payload)
        elif kind == "browser_login":
            self._job_browser_login(payload)
        elif kind == "logout":
            self._job_logout(payload)
        elif kind == "retry_ready":
            self._job_retry_ready(payload)
        elif kind == "load_detail":
            self._job_load_detail(payload)
        elif kind == "download_gallery":
            self._job_download_gallery(payload)
        elif kind == "shutdown":
            self._stop_event.set()
        else:
            log.warning("未知任务类型: %s", kind)

    def _handle_api_error(self, kind: str, payload: dict[str, Any], exc: ApiError) -> None:
        log.warning("任务 %s 遇到接口错误 [%s]: %s", kind, exc.kind, exc.message)
        if kind == "load_page":
            self.page_failed.emit(
                {
                    "load_id": payload.get("load_id"),
                    "kind": exc.kind,
                    "message": exc.message,
                    "status": exc.status,
                    "partial": [],
                }
            )
        elif kind == "check_login":
            self.login_action.emit({"action": "check_login", "ok": False, "message": exc.message})
            self.notice.emit({"kind": exc.kind, "message": exc.message})
        elif kind in ("open_login", "reload_login"):
            self.login_action.emit({"action": "open_login", "ok": False, "message": exc.message})
        elif kind in ("password_login", "browser_login"):
            self.login_action.emit({"action": kind, "ok": False, "message": exc.message})
        elif kind == "logout":
            self.login_action.emit({"action": "logout", "ok": False, "message": exc.message})
        elif kind == "retry_ready":
            self.browser_ready.emit(
                {
                    "browser": "Microsoft Edge" if self._current_channel == "msedge" else "Google Chrome（备用）",
                    "channel": self._current_channel,
                    "profile": str(self._profile_dir),
                    "blocked_kind": exc.kind,
                    "message": exc.message,
                }
            )
        elif kind == "load_detail":
            self.detail_failed.emit(
                {"hash_id": payload.get("hash_id"), "kind": exc.kind, "message": exc.message}
            )
        elif kind == "download_gallery":
            urls = list(payload.get("urls") or [])
            self.gallery_ready.emit(
                {
                    "hash_id": payload.get("hash_id"),
                    "downloaded": 0,
                    "missing": urls,
                    "total": len(urls),
                    "cached": 0,
                    "error_kind": exc.kind,
                    "message": exc.message,
                }
            )
        else:
            self.notice.emit({"kind": exc.kind, "message": exc.message})

    def _handle_unexpected_error(self, kind: str, payload: dict[str, Any], exc: Exception) -> None:
        message = f"发生未预期错误：{exc}"
        if kind == "load_page":
            self.page_failed.emit(
                {
                    "load_id": payload.get("load_id"),
                    "kind": "browser",
                    "message": message,
                    "status": None,
                    "partial": [],
                }
            )
        elif kind in ("check_login", "open_login", "reload_login", "logout", "password_login", "browser_login"):
            action = "open_login" if kind == "reload_login" else kind
            self.login_action.emit({"action": action, "ok": False, "message": message})
        elif kind == "retry_ready":
            self.browser_failed.emit(message)
        elif kind == "load_detail":
            self.detail_failed.emit({"hash_id": payload.get("hash_id"), "kind": "browser", "message": message})
        elif kind == "download_gallery":
            urls = list(payload.get("urls") or [])
            self.gallery_ready.emit(
                {
                    "hash_id": payload.get("hash_id"),
                    "downloaded": 0,
                    "missing": urls,
                    "total": len(urls),
                    "cached": 0,
                    "error_kind": "browser",
                    "message": message,
                }
            )
        else:
            self.notice.emit({"kind": "browser", "message": message})

    # ------------------------------------------------------------------ 浏览器启动/清理
    def _launch_browser(self) -> bool:
        channels = [self.channel]
        if self.channel == "msedge":
            channels.append("chrome")
        errors: list[str] = []
        for channel in channels:
            profile = profile_dir_for(channel, self.profile_root)
            profile.mkdir(parents=True, exist_ok=True)
            pw = None
            try:
                pw = sync_playwright().start()
                # chromium_sandbox=True：不传 --no-sandbox，避免 Edge 出现“不受支持的命令行标志”提示，同时保留沙箱
                # --disable-background-mode：关闭工具窗口后 Edge 不驻留后台，配置目录锁能及时释放
                # --window-position=-32000,-32000：后台隐藏模式，窗口先创建在屏幕外，再通过 Win32 隐藏（从任务栏移除）
                args = [
                    "--window-size=1380,920",
                    "--disable-background-mode",
                    # 后台隐藏运行时，禁止 Edge 在屏幕左上角弹出“翻译此页”气泡 / 崩溃恢复气泡
                    "--disable-translate",
                    "--disable-features=Translate,TranslateUI,msEdgeTranslate,msEdgeDefine",
                    "--disable-session-crashed-bubble",
                    "--hide-crash-restore-bubble",
                ]
                if self.hidden_window:
                    args.append(f"--window-position={window_control.OFFSCREEN_LIMIT},-32000")
                context = pw.chromium.launch_persistent_context(
                    user_data_dir=str(profile),
                    channel=channel,
                    headless=False,
                    viewport={"width": 1440, "height": 900},
                    locale="en-US",
                    chromium_sandbox=True,
                    args=args,
                )
                self._pw = pw
                self._context = context
                self._current_channel = channel
                self._profile_dir = profile
                pages = list(context.pages)
                self._page = pages[0] if pages else context.new_page()
                for extra in pages[1:]:
                    try:
                        extra.close()
                    except Exception:
                        pass
                self._page.set_default_timeout(30000)
                self._login_page = None
                self._hwnd = None
                self._window_hidden = False
                try:
                    self._cdp = context.new_cdp_session(self._page)
                    self._cdp.send("Network.enable")
                    self._cdp.send("Network.setCacheDisabled", {"cacheDisabled": True})
                except Exception:
                    self._cdp = None
                    log.warning("无法启用 CDP 缓存禁用，图库图片仍会尝试加载", exc_info=True)
                self._hide_browser_window(initial=True)
                break
            except Exception as exc:
                errors.append(f"{channel}: {self._friendly_error(exc)}")
                try:
                    if pw is not None:
                        pw.stop()
                except Exception:
                    pass
                self._pw = None
                self._context = None
                self._page = None
                log.warning("浏览器通道 %s 启动失败: %s", channel, exc)
        if self._context is None:
            raise RuntimeError("无法启动 Microsoft Edge（或备用 Chrome）。请确认已安装 Edge，且没有其他程序占用应用专用配置目录。\n" + "\n".join(errors[-2:]))
        return self._goto_home()

    def _cleanup(self) -> None:
        self._terminate_clean_login()
        try:
            if self._login_page is not None and not self._login_page.is_closed():
                self._login_page.close()
        except Exception:
            pass
        self._login_page = None
        try:
            if self._cdp is not None:
                self._cdp.detach()
        except Exception:
            pass
        self._cdp = None
        try:
            if self._context is not None:
                self._context.close()
        except Exception:
            log.warning("关闭浏览器上下文失败", exc_info=True)
        self._context = None
        self._page = None
        self._hwnd = None
        self._window_hidden = False
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            log.warning("停止 Playwright 失败", exc_info=True)
        self._pw = None
        try:
            if self._cache is not None:
                self._cache.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ 页面就绪/挑战检测
    @staticmethod
    def _is_closed_error(exc: BaseException) -> bool:
        """判断异常是否因为 Edge 窗口/页面/上下文被关闭（注意排除 net::ERR_* 网络错误）。"""
        text = str(exc).lower()
        # net::ERR_CONNECTION_CLOSED 等是网络层错误，不是浏览器窗口被关闭
        if "net::err_" in text:
            return False
        return (
            "has been closed" in text
            or "target closed" in text
            or "browser has disconnected" in text
            or "browser has been closed" in text
        )

    @staticmethod
    def _friendly_error(exc: BaseException) -> str:
        """把 Playwright 的长错误信息压缩成一行可读文字（去掉 Browser logs 等细节）。"""
        text = str(exc).strip()
        for marker in ("\nBrowser logs", "\nCall log", "\n==="):
            idx = text.find(marker)
            if idx > 0:
                text = text[:idx]
        first = text.splitlines()[0].strip() if text else exc.__class__.__name__
        return first[:180]

    def _browser_alive(self) -> bool:
        """Edge 窗口是否仍然打开且可用。"""
        if self._context is None or self._page is None:
            return False
        try:
            if self._page.is_closed():
                return False
            _ = self._context.pages  # 上下文被关闭时访问会抛异常
            return True
        except Exception:
            return False

    def _restart_browser(self, reason: str = "") -> bool:
        """Edge 窗口被手动关闭或上下文失效时，用同一个应用专用配置目录重新启动 Edge。"""
        log.warning("Edge 窗口不可用（%s），正在重新启动浏览器…", reason or "已关闭")
        self._close_login_page()
        try:
            if self._cdp is not None:
                self._cdp.detach()
        except Exception:
            pass
        self._cdp = None
        try:
            if self._context is not None:
                self._context.close()
        except Exception:
            pass
        self._context = None
        self._page = None
        self._hwnd = None
        self._window_hidden = False
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._pw = None
        self._public_token = None
        try:
            ok = self._launch_browser()
        except Exception as exc:
            log.error("重新启动 Edge 失败: %s", exc, exc_info=True)
            return False
        if ok:
            log.info("Edge 已重新启动（配置目录：%s）", self._profile_dir)
        return ok

    # ------------------------------------------------------------------ 后台隐藏窗口
    def _hide_browser_window(self, initial: bool = False) -> None:
        """隐藏工具专用 Edge 窗口（后台运行，不显示窗口也不占任务栏）。"""
        if not self.hidden_window or not window_control.IS_WINDOWS:
            return
        hwnd = self._hwnd if window_control.is_window(self._hwnd) else None
        if hwnd is None:
            hwnd = window_control.wait_for_offscreen_window(2.5 if initial else 1.0)
        if not hwnd:
            log.warning("未找到工具专用 Edge 窗口句柄，跳过隐藏（窗口仍位于屏幕外）")
            return
        self._hwnd = hwnd
        if window_control.hide_window(hwnd):
            self._window_hidden = True
            if initial:
                log.info("Edge 已在后台隐藏运行（配置目录：%s）", self._profile_dir)
        else:
            log.warning("隐藏 Edge 窗口失败（窗口仍位于屏幕外）")

    def _reveal_browser_window(self, reason: str = "") -> None:
        """把后台隐藏的 Edge 窗口恢复到屏幕中央并置前，供用户完成人机验证/登录。"""
        page = None
        try:
            if self._login_page is not None and not self._login_page.is_closed():
                page = self._login_page
            elif self._page is not None and not self._page.is_closed():
                page = self._page
        except Exception:
            page = None
        if not self.hidden_window or not window_control.IS_WINDOWS:
            try:
                if page is not None:
                    page.bring_to_front()
            except Exception:
                pass
            return
        hwnd = self._hwnd if window_control.is_window(self._hwnd) else None
        if hwnd is None:
            hwnd = window_control.find_offscreen_window()
        if hwnd:
            self._hwnd = hwnd
            if window_control.reveal_window(hwnd):
                if self._window_hidden:
                    log.info("已显示 Edge 窗口（%s）", reason or "需要人工操作")
                self._window_hidden = False
            else:
                log.warning("恢复 Edge 窗口失败（%s）", reason or "需要人工操作")
        try:
            if page is not None:
                page.bring_to_front()
        except Exception:
            pass

    def _page_state(self) -> tuple[str, str]:
        try:
            title = self._page.title() or ""
        except Exception:
            title = ""
        try:
            body = self._page.locator("body").inner_text(timeout=1500)[:600]
        except Exception:
            body = ""
        return title, body

    def _page_ready(self) -> bool:
        if self._page is None:
            return False
        try:
            url = self._page.url or ""
        except Exception:
            return False
        if not url.startswith(BASE_URL):
            return False
        title, body = self._page_state()
        # 人机验证页（含 Cloudflare 新版 “One more step” 页面）一律视为未就绪
        if _looks_like_challenge(title) or _looks_like_challenge(body):
            return False
        return "artstation" in title.lower() or "artstation" in body.lower()

    def _page_shows_challenge(self) -> bool:
        if self._page is None:
            return False
        try:
            title = self._page.title() or ""
        except Exception:
            title = ""
        try:
            body = self._page.locator("body").inner_text(timeout=1200)[:900]
        except Exception:
            body = ""
        return _looks_like_challenge(title) or _looks_like_challenge(body)

    def _navigate(self, page, url: str, attempts: int = 3) -> bool:
        """打开页面；网络被重置/超时等临时错误自动重试，窗口被关闭等错误直接抛出。"""
        self._last_nav_error = ""
        for i in range(max(1, attempts)):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                return True
            except Exception as exc:
                if self._is_closed_error(exc):
                    raise
                self._last_nav_error = self._friendly_error(exc)
                log.warning("打开页面 %s 异常（第 %d/%d 次）: %s", url, i + 1, attempts, self._last_nav_error)
                if i < attempts - 1:
                    time.sleep(1.5)
        return False

    def _goto_home(self) -> bool:
        """打开 ArtStation 首页；如遇 Cloudflare 验证，仅等待用户完成，不尝试绕过。"""
        if self._page is None:
            return False
        if self._page_ready():
            return True
        # 重新打开首页：若验证页挂件未加载/卡住，重试时重新加载可让其重新渲染
        self._navigate(self._page, HOME_URL)
        deadline = time.time() + 35
        fronted = False
        while time.time() < deadline:
            if self._stop_event.is_set():
                return False
            if self._page_ready():
                return True
            if not fronted and self._page_shows_challenge():
                # 出现人机验证时把后台隐藏的 Edge 窗口恢复到屏幕中央并置前，方便用户手动完成验证
                fronted = True
                self._reveal_browser_window("首页出现人机验证")
            time.sleep(1.5)
        return self._page_ready()

    def _not_ready_info(self) -> tuple[str, str]:
        """首页未就绪时区分“人机验证”和“网络连接异常”，用于界面提示。"""
        if self._page_shows_challenge():
            return "challenge", "ArtStation 返回了人机验证页面。请在 Edge 窗口中完成验证后点击“重试”。"
        detail = f"（{self._last_nav_error}）" if self._last_nav_error else ""
        return "network", f"无法连接 ArtStation{detail}。请检查网络连接后点击“重试”。"

    def _ensure_ready(self) -> None:
        if not self._browser_alive():
            # 用户关闭了工具打开的 Edge 窗口：自动重新启动（同一配置目录，登录会话保留）
            self._restart_browser("页面或 Edge 窗口已关闭")
            if not self._browser_alive():
                raise ApiError(
                    "browser",
                    "工具打开的 Edge 窗口已被关闭，且自动重新启动失败。请确认 Microsoft Edge 可用后重试。",
                )
        if self._page_ready():
            return
        if not self._goto_home():
            if self._page_shows_challenge():
                raise ApiError(
                    "challenge",
                    "ArtStation 返回了人机验证或访问限制页面。已暂停操作，不会尝试绕过；请在 Edge 窗口中完成验证后重试。",
                    403,
                )
            detail = f"（{self._last_nav_error}）" if self._last_nav_error else ""
            raise ApiError(
                "network",
                f"无法连接 ArtStation{detail}。已暂停操作，请检查网络后点击“重试”。",
            )

    # ------------------------------------------------------------------ 接口请求
    def _throttle(self, kind: str) -> None:
        interval = self.search_interval if kind == "search" else self.detail_interval
        last = self._last_search_start if kind == "search" else self._last_detail_start
        now = time.monotonic()
        wait = interval - (now - last)
        if wait > 0:
            time.sleep(wait)
        current = time.monotonic()
        if kind == "search":
            self._last_search_start = current
        else:
            self._last_detail_start = current

    def _fetch_raw(self, method: str, path: str, body: Any = None, headers: Optional[dict[str, str]] = None) -> dict[str, Any]:
        if self._page is None:
            raise ApiError("browser", "浏览器页面尚未就绪。")
        js = """
        async ({url, method, body, headers}) => {
          try {
            const opt = {method: method, credentials: 'include', headers: headers || {}};
            if (body !== null && body !== undefined) {
              opt.headers['Content-Type'] = 'application/json';
              opt.body = JSON.stringify(body);
            }
            const r = await fetch(url, opt);
            const text = await r.text();
            return {status: r.status, text: text, url: r.url || ''};
          } catch (e) {
            return {status: -1, text: String(e), url: ''};
          }
        }
        """
        for attempt in range(2):
            if self._page is None or self._page.is_closed():
                if not self._restart_browser("请求前发现 Edge 页面已关闭"):
                    raise ApiError("browser", "Edge 窗口已被关闭，且自动重新启动失败。")
            try:
                result = self._page.evaluate(
                    js, {"url": path, "method": method, "body": body, "headers": headers or {}}
                )
                break
            except Exception as exc:
                if attempt == 0 and self._is_closed_error(exc):
                    # Edge 窗口在请求过程中被关闭：重启浏览器后重试一次
                    if not self._restart_browser("请求过程中 Edge 窗口被关闭"):
                        raise ApiError("browser", "Edge 窗口已被关闭，且自动重新启动失败。") from exc
                    continue
                raise ApiError("browser", f"浏览器内请求失败：{self._friendly_error(exc)}") from exc
        else:  # pragma: no cover - 两次都在关闭后失败
            raise ApiError("browser", "Edge 窗口已被关闭，且自动重新启动失败。")
        if not isinstance(result, dict):
            raise ApiError("browser", "浏览器返回了无法识别的结果。")
        return result

    def _parse_response(self, res: dict[str, Any], what: str) -> Any:
        status = int(res.get("status", -1))
        text = str(res.get("text") or "")
        if status == -1:
            raise ApiError("browser", f"{what}失败：{text[:200]}")
        if status == 200:
            try:
                return json.loads(text)
            except Exception as exc:
                raise ApiError("api", f"{what}返回的内容不是有效 JSON。") from exc
        if status == 412:
            raise ApiError("csrf", "ArtStation 校验令牌已失效，请重试。", status)
        if status == 401:
            raise ApiError("auth", "ArtStation 要求重新登录（HTTP 401）。", status)
        if status == 403:
            if _looks_like_challenge(text):
                raise ApiError(
                    "challenge",
                    "ArtStation 返回了人机验证（HTTP 403）。已暂停，不会尝试绕过；请在 Edge 窗口完成验证后重试。",
                    status,
                )
            raise ApiError("forbidden", "ArtStation 拒绝了本次请求（HTTP 403）。已暂停，请稍后重试。", status)
        if status == 429:
            raise ApiError(
                "rate_limit",
                "ArtStation 提示请求过于频繁（HTTP 429）。已暂停加载，不会自动重试；请等待几分钟后再试。",
                status,
            )
        # 其他 4xx/5xx：尽量读取接口 message
        message = ""
        code = ""
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                message = str(data.get("message") or data.get("error") or data.get("data") or "")
                code = str(data.get("code") or "")
        except Exception:
            message = text[:160]
        if code == "page" or "product of page" in message:
            raise ApiError(
                "api_limit",
                "已达到 ArtStation 搜索接口的分页上限（page × per_page ≤ 10000）。",
                status,
            )
        if status == 404:
            raise ApiError("not_found", f"{what}不存在或已被删除（HTTP 404）。", status)
        if status >= 500:
            raise ApiError("api", f"ArtStation 服务暂时不可用（HTTP {status}）。{message}", status)
        raise ApiError("api", f"{what}失败（HTTP {status}）。{message}", status)

    def _get_public_token(self, force: bool = False) -> str:
        if self._public_token and not force:
            return self._public_token
        res = self._fetch_raw(
            "POST",
            "/api/v2/csrf_protection/token.json",
            body={"create_csrf_token_request": "true"},
            headers={"Accept": "application/json"},
        )
        data = self._parse_response(res, "获取公开校验令牌")
        token = data.get("public_csrf_token") if isinstance(data, dict) else None
        if not token:
            raise ApiError("api", "未能从 ArtStation 获取公开校验令牌。")
        self._public_token = str(token)
        return self._public_token

    def _search_projects(self, year_key: str, page: int, per_page: int) -> dict[str, Any]:
        self._ensure_ready()
        self._throttle("search")
        year = year_key_to_int(year_key)
        body = {
            "query": "",
            "page": int(page),
            "per_page": int(per_page),
            "sorting": "likes",
            "pro_first": "0",
            "filters": [
                {
                    "field": "published_at",
                    "method": "date_range",
                    "value": search_date_range(year),
                }
            ],
            "additional_fields": [],
        }
        last_error: Optional[ApiError] = None
        for attempt in range(2):
            token = self._get_public_token(force=attempt > 0)
            res = self._fetch_raw(
                "POST",
                "/api/v2/search/projects.json",
                body=body,
                headers={"Accept": "application/json", "public-csrf-token": token},
            )
            try:
                data = self._parse_response(res, "搜索作品")
            except ApiError as exc:
                if exc.kind == "csrf" and attempt == 0:
                    last_error = exc
                    continue
                raise
            if not isinstance(data, dict) or not isinstance(data.get("data"), list):
                raise ApiError("api", "搜索接口返回的数据结构不符合预期。")
            return data
        raise last_error or ApiError("csrf", "ArtStation 校验令牌已失效，请重试。")

    def _fetch_project_detail(self, hash_id: str) -> dict[str, Any]:
        self._ensure_ready()
        self._throttle("detail")
        res = self._fetch_raw(
            "GET",
            f"/projects/{hash_id}.json",
            headers={"Accept": "application/json"},
        )
        data = self._parse_response(res, "获取作品详情")
        if not isinstance(data, dict) or not data.get("id"):
            raise ApiError("api", "作品详情数据结构不符合预期。")
        return data

    # ------------------------------------------------------------------ 登录
    def _close_login_page(self) -> None:
        try:
            if self._login_page is not None and not self._login_page.is_closed():
                self._login_page.close()
        except Exception:
            pass
        self._login_page = None

    def _check_login_internal(self, initial: bool = False, emit: bool = True) -> dict[str, Any]:
        self._ensure_ready()
        res = self._fetch_raw("GET", "/api/v2/auth/user_data.json", headers={"Accept": "application/json"})
        data = self._parse_response(res, "检测登录状态")
        status = parse_user_status(data)
        if status["logged_in"]:
            self._was_logged_in = True
            self._expired_notified = False
            self._settings["last_login"] = {
                "id": status.get("id"),
                "username": status.get("username"),
                "full_name": status.get("full_name"),
                "display_name": status.get("display_name"),
            }
            self._write_settings()
            self._close_login_page()
            # 登录成功：后台隐藏模式重新收起 Edge 窗口
            self._hide_browser_window()
            if emit:
                self.login_changed.emit(status)
            return status

        # 游客状态
        previous = self._settings.get("last_login") if initial else None
        was_logged_in = self._was_logged_in or bool(previous)
        self._was_logged_in = False
        if emit:
            self.login_changed.emit(status)
        if was_logged_in and not self._expired_notified:
            self._expired_notified = True
            self._settings.pop("last_login", None)
            self._write_settings()
            if emit:
                self.login_expired.emit(
                    {
                        "message": "登录状态已失效，请重新登录。公共作品数据仍可以游客模式浏览。",
                        "previous": previous or {},
                    }
                )
        return status

    def _job_check_login(self, payload: dict[str, Any]) -> None:
        try:
            status = self._check_login_internal(initial=False, emit=True)
            self.login_action.emit({"action": "check_login", "ok": True, "status": status, "message": ""})
        except ApiError as exc:
            self.login_action.emit({"action": "check_login", "ok": False, "message": exc.message})
            if exc.kind in ("challenge", "rate_limit", "forbidden", "browser", "network"):
                self.notice.emit({"kind": exc.kind, "message": exc.message})

    def _open_login_page_once(self, reload: bool = False, reveal: bool = True) -> None:
        """在当前 Edge 上下文中打开（或置前/重新加载）ArtStation 登录页。

        reveal=False 时保持后台隐藏（用于软件内登录表单提交：验证通过前不弹窗口）。
        """
        if self._context is None:
            raise ApiError("browser", "浏览器尚未启动。")
        if self._login_page is None or self._login_page.is_closed():
            self._login_page = self._context.new_page()
            self._login_page.set_default_timeout(45000)
            if not self._navigate(self._login_page, LOGIN_URL):
                raise ApiError(
                    "network",
                    f"打开登录页失败：无法连接 ArtStation（{self._last_nav_error or '网络异常'}）。请检查网络后重试。",
                )
        elif reload:
            # 验证页挂件空白/卡住时，由用户主动触发重新加载，让验证脚本重新渲染
            if not self._navigate(self._login_page, LOGIN_URL):
                raise ApiError(
                    "network",
                    f"重新加载登录页失败：无法连接 ArtStation（{self._last_nav_error or '网络异常'}）。请检查网络后重试。",
                )
        if reveal:
            self._reveal_browser_window("打开登录页")

    def _job_open_login(self, payload: dict[str, Any]) -> None:
        reload = bool(payload.get("reload"))
        try:
            if not self._browser_alive():
                # 工具打开的 Edge 窗口被关闭：自动重启后再打开登录页
                self._restart_browser("打开登录页前发现 Edge 窗口已关闭")
                if not self._browser_alive():
                    raise ApiError("browser", "工具打开的 Edge 窗口已被关闭，且自动重新启动失败。请重新打开本工具后再试。")
            try:
                self._open_login_page_once(reload=reload)
            except ApiError:
                raise
            except Exception as exc:
                if not self._is_closed_error(exc):
                    raise
                # 打开登录页的瞬间 Edge 窗口被关闭：重启后重试一次
                log.warning("打开登录页时 Edge 窗口被关闭，重启浏览器后重试")
                self._close_login_page()
                if not self._restart_browser("打开登录页时 Edge 窗口被关闭"):
                    raise ApiError("browser", "工具打开的 Edge 窗口已被关闭，且自动重新启动失败。请重新打开本工具后再试。") from exc
                self._open_login_page_once(reload=reload)
            if reload:
                message = (
                    "已重新加载 Edge 登录页并显示 Edge 窗口。请在窗口中完成登录（包括可能出现的“One more step”人机验证），"
                    "然后点击“检测登录状态”。"
                )
            else:
                message = (
                    "已在 Edge 窗口中打开 ArtStation 登录页（后台浏览器窗口已为你恢复显示）。请在 Edge 里手动完成登录"
                    "（若出现“One more step”人机验证，需要你在 Edge 窗口中完成），然后点击“检测登录状态”。"
                )
            self.login_action.emit({"action": "open_login", "ok": True, "message": message})
        except ApiError as exc:
            if not reload:
                self._close_login_page()
            self.login_action.emit({"action": "open_login", "ok": False, "message": exc.message})
        except Exception as exc:
            if not reload:
                self._close_login_page()
            log.warning("打开登录页失败: %s", exc, exc_info=True)
            if self._is_closed_error(exc):
                message = "Edge 窗口刚刚被关闭，登录页未能打开。请再点击一次“打开 Edge 登录页”，工具会自动重新启动 Edge。"
            else:
                message = f"打开登录页失败：{self._friendly_error(exc)}"
            self.login_action.emit({"action": "open_login", "ok": False, "message": message})

    # ------------------------------------------------------------------ 普通 Edge 窗口登录（推荐）
    def _shutdown_context_for_clean_login(self) -> None:
        """关闭 Playwright 驱动的后台 Edge，释放配置目录锁，供普通 Edge 窗口用同一配置目录登录。"""
        self._close_login_page()
        try:
            if self._cdp is not None:
                self._cdp.detach()
        except Exception:
            pass
        self._cdp = None
        try:
            if self._context is not None:
                self._context.close()
        except Exception:
            log.warning("关闭后台浏览器上下文失败", exc_info=True)
        self._context = None
        self._page = None
        self._hwnd = None
        self._window_hidden = False
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            log.warning("停止 Playwright 失败", exc_info=True)
        self._pw = None
        self._public_token = None

    def _terminate_clean_login(self) -> None:
        """关闭“普通 Edge 登录窗口”进程树，并等待配置目录锁释放。"""
        proc = self._clean_login_proc
        self._clean_login_proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                if os.name == "nt":
                    # 先发送普通关闭请求（等价于用户点窗口关闭），超时再强制结束进程树
                    try:
                        subprocess.run(["taskkill", "/PID", str(proc.pid)], capture_output=True, timeout=15)
                    except Exception:
                        pass
                try:
                    proc.wait(timeout=6)
                except Exception:
                    try:
                        if os.name == "nt":
                            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=20)
                        else:
                            proc.kill()
                        proc.wait(timeout=5)
                    except Exception:
                        log.warning("结束普通 Edge 登录窗口失败（pid=%s）", proc.pid, exc_info=True)
        except Exception:
            log.warning("关闭普通 Edge 登录窗口失败", exc_info=True)
        time.sleep(0.8)

    def _job_browser_login(self, payload: dict[str, Any]) -> None:
        """推荐登录方式：用同一配置目录打开一个普通（非自动化）Edge 窗口由用户登录，随后自动接管会话。"""
        timeout = float(payload.get("timeout") or max(self.login_timeout * 4, 600.0))

        def fail(message: str) -> None:
            log.info("普通窗口登录未完成：%s", message)
            self.login_action.emit({"action": "browser_login", "ok": False, "message": message})

        try:
            exe = window_control.find_browser_executable()
            if not exe:
                fail("未找到 Microsoft Edge 或 Chrome 可执行文件，无法打开普通登录窗口。")
                return
            self._profile_dir.mkdir(parents=True, exist_ok=True)
            # 先关闭后台自动化 Edge，释放配置目录（同一目录不能同时被两个浏览器进程使用）
            self._shutdown_context_for_clean_login()
            self._clean_login_finish.clear()
            # 显式指定屏幕内位置：配置目录里可能保存着后台窗口的屏幕外坐标（-32000），不能让它继承
            pos_x, pos_y = window_control.centered_window_position(1380, 920)
            args = [
                exe,
                f"--user-data-dir={self._profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
                "--window-size=1380,920",
                f"--window-position={pos_x},{pos_y}",
                LOGIN_URL,
            ]
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
            proc = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            self._clean_login_proc = proc
            log.info("已打开普通 Edge 登录窗口（pid=%s，配置目录：%s）", proc.pid, self._profile_dir)
            self.login_action.emit(
                {
                    "action": "login_prompt",
                    "ok": True,
                    "stage": "clean_window",
                    "message": "已打开普通 Edge 窗口（不带自动化特征，风控概率最低）。请在该窗口中输入账号密码并完成可能的人机验证（One more step）；登录成功后关闭该 Edge 窗口，或点击下方“登录完成，检测并接管”，软件会自动检测并接管登录状态…",
                }
            )
            closed_by_user = False
            deadline = time.time() + timeout
            while time.time() < deadline and not self._stop_event.is_set():
                if proc.poll() is not None:
                    closed_by_user = True
                    break
                if self._clean_login_finish.is_set():
                    break
                time.sleep(0.8)
            if self._stop_event.is_set():
                self._terminate_clean_login()
                return
            timed_out = not closed_by_user and not self._clean_login_finish.is_set()
            if closed_by_user:
                log.info("用户已关闭普通 Edge 登录窗口，开始接管检测")
            self._terminate_clean_login()
            self._clean_login_finish.clear()
            # 用同一配置目录重新启动后台隐藏的 Playwright Edge，接管登录会话
            self._restart_browser("普通窗口登录结束，重新接管")
            if not self._browser_alive():
                fail("登录窗口已关闭，但后台浏览器重新启动失败。请稍后点击“检测登录状态”或重试。")
                return
            self._ensure_ready()
            status = self._check_login_internal(initial=False, emit=True)
            self._hide_browser_window()
            if status.get("logged_in"):
                log.info("普通窗口登录成功，已接管会话")
                self.login_action.emit(
                    {
                        "action": "browser_login",
                        "ok": True,
                        "status": status,
                        "message": "登录成功，会话已保存到工具独立 Edge 配置（下次启动自动复用，无需重复登录）。",
                    }
                )
            elif timed_out:
                fail("等待超时，未检测到登录状态。请重新点击“普通 Edge 窗口登录（推荐）”，在窗口中完成登录后再关闭窗口。")
            else:
                fail("未检测到登录状态。请确认已在普通 Edge 窗口中完成登录（包括可能的人机验证）后重试；也可再次点击“普通 Edge 窗口登录（推荐）”。")
        except ApiError as exc:
            fail(exc.message)
        except Exception as exc:
            log.warning("普通窗口登录失败: %s", self._friendly_error(exc), exc_info=True)
            fail(f"普通窗口登录失败：{self._friendly_error(exc)}")

    # ------------------------------------------------------------------ 软件内账号登录
    @staticmethod
    def _login_has_form(page) -> bool:
        try:
            return page.locator("#user_email").count() > 0 and page.locator("#user_password").count() > 0
        except Exception:
            return False

    def _login_page_stage(self, page) -> tuple[str, str]:
        """判断登录标签页当前所处的阶段：form / challenge / 2fa / otp / error / unknown。"""
        try:
            url = page.url or ""
        except Exception:
            url = ""
        try:
            info = page.evaluate(
                """() => {
                  const out = {challenge: false, text: ''};
                  const root = document.getElementById('talon_container_artstation_prod');
                  if (root) {
                    const cs = getComputedStyle(root);
                    const r = root.getBoundingClientRect();
                    out.challenge = cs.display !== 'none' && cs.visibility !== 'hidden'
                      && parseFloat(cs.opacity || '1') > 0.1 && r.width > 50 && r.height > 50;
                  }
                  out.text = (document.body ? document.body.innerText : '').slice(0, 4000);
                  return out;
                }"""
            )
        except Exception:
            info = {"challenge": False, "text": ""}
        text = str(info.get("text") or "")
        lower = text.lower()
        if "/2fa" in url:
            return "2fa", ""
        if "/otp" in url:
            return "otp", ""
        # 登录被风控拒绝时前端会跳回首页并带上 authentication_error 参数
        if "authentication_error=" in url:
            code = url.split("authentication_error=", 1)[1].split("&", 1)[0].split("#", 1)[0]
            return "error", code.strip() or "forbidden_authentication_method"
        if info.get("challenge") or "one more step" in lower or "complete a security check" in lower or "security check to continue" in lower:
            return "challenge", ""
        for msg in (
            "Invalid email or password",
            "Too many requests, please try again later",
            "Captcha token is invalid",
            "Sign in failed. Reload page and repeat attempt",
            "Sign in failed",
            "Something went wrong",
        ):
            if msg.lower() in lower:
                return "error", msg
        if self._login_has_form(page):
            return "form", ""
        return "unknown", ""

    @staticmethod
    def _login_error_text(detail: str) -> str:
        detail = (detail or "").strip()
        if detail == "Invalid email or password":
            return "登录失败：邮箱或密码不正确，请检查后重试。"
        if detail.startswith("Too many requests"):
            return "登录失败：请求过于频繁（HTTP 429），风控已升级，请等待几分钟后再试。"
        if detail == "Captcha token is invalid":
            return "登录失败：人机验证令牌无效，请重新尝试。"
        if "forbidden_authentication_method" in detail:
            return "登录失败：ArtStation 风控拒绝了本次自动登录（forbidden_authentication_method）。请改用“普通 Edge 窗口登录（推荐）”，在普通窗口中完成登录。"
        if detail.startswith("Sign in failed"):
            return "登录失败：ArtStation 风控校验未通过（Sign in failed）。请改用“普通 Edge 窗口登录（推荐）”，在普通窗口中完成登录。"
        return f"登录失败：{detail or '未知错误'}。请稍后重试，或改用“普通 Edge 窗口登录（推荐）”。"

    def _login_session_status(self) -> dict[str, Any]:
        try:
            res = self._fetch_raw("GET", "/api/v2/auth/user_data.json", headers={"Accept": "application/json"})
            data = self._parse_response(res, "检测登录状态")
            return parse_user_status(data)
        except ApiError:
            return parse_user_status(None)

    def _job_password_login(self, payload: dict[str, Any]) -> None:
        """软件内账号登录：在后台登录标签页填入邮箱/密码并提交。

        密码只写入工具专用 Edge 的登录页表单，不会被记录、保存或上传到其他位置。
        ArtStation/Epic 的 Talon(hCaptcha) 人机验证、两步验证必须由真人在弹窗中完成，工具不绕过。
        """
        email = str(payload.get("email") or "").strip()
        password = str(payload.get("password") or "")
        timeout = float(payload.get("timeout") or self.login_timeout)

        def fail(message: str) -> None:
            log.info("软件内登录未完成：%s", message)
            self.login_action.emit({"action": "password_login", "ok": False, "message": message})

        if not email or not password:
            fail("请输入 ArtStation 账号邮箱和密码。")
            return
        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            fail("邮箱格式不正确，请输入注册 ArtStation 时使用的邮箱地址。")
            return
        try:
            if not self._browser_alive():
                self._restart_browser("账号登录前发现浏览器已关闭")
                if not self._browser_alive():
                    fail("浏览器尚未就绪，且自动重新启动失败。请稍后重试。")
                    return
            self._ensure_ready()
            # 在后台登录标签页打开全新登录页（不弹窗口）
            self._open_login_page_once(reload=True, reveal=False)
            page = self._login_page
            if page is None:
                fail("无法打开 ArtStation 登录页。")
                return

            # 等待登录表单渲染；若登录页本身先出现人机验证，则弹窗让用户完成
            prompted = ""
            deadline = time.time() + 45
            while time.time() < deadline and not self._stop_event.is_set():
                stage, _detail = self._login_page_stage(page)
                if stage == "form":
                    break
                if stage == "challenge" and prompted != "page_challenge":
                    prompted = "page_challenge"
                    self._reveal_browser_window("登录页出现人机验证")
                    self.login_action.emit(
                        {
                            "action": "login_prompt",
                            "ok": True,
                            "stage": "page_challenge",
                            "message": "登录页要求先完成人机验证：请在已弹出的 Edge 窗口中完成验证，工具会自动继续提交登录…",
                        }
                    )
                time.sleep(0.6)
            if not self._login_has_form(page):
                fail("未能打开 ArtStation 登录表单（可能遇到人机验证或网络异常）。请重试，或改用“普通 Edge 窗口登录（推荐）”。")
                return

            try:
                page.fill("#user_email", email)
                page.fill("#user_password", password)
                page.click(".btn-signin")
            except Exception as exc:
                log.warning("提交登录表单失败: %s", self._friendly_error(exc))
                fail("提交登录失败：登录页可能已变化，请改用“普通 Edge 窗口登录（推荐）”。")
                return
            password = ""  # 提交后不再保留明文
            self.login_action.emit(
                {
                    "action": "login_prompt",
                    "ok": True,
                    "stage": "submitting",
                    "message": "已在后台提交账号，正在等待 ArtStation 响应…",
                }
            )

            deadline = time.time() + timeout
            while time.time() < deadline and not self._stop_event.is_set():
                if not self._browser_alive():
                    fail("Edge 窗口已被关闭，登录中断。请重试。")
                    return
                if self._login_session_status().get("logged_in"):
                    log.info("软件内登录成功")
                    self._close_login_page()
                    status = self._check_login_internal(initial=False, emit=True)
                    self._hide_browser_window()
                    self.login_action.emit(
                        {
                            "action": "password_login",
                            "ok": True,
                            "status": status,
                            "message": "登录成功，会话已保存到工具独立 Edge 配置（下次启动自动复用，无需重复登录）。",
                        }
                    )
                    return
                stage, detail = self._login_page_stage(page)
                if stage == "challenge" and prompted != "challenge":
                    prompted = "challenge"
                    self._reveal_browser_window("登录需要完成人机验证")
                    self.login_action.emit(
                        {
                            "action": "login_prompt",
                            "ok": True,
                            "stage": "challenge",
                            "message": "已在后台提交账号。ArtStation 要求人机验证（One more step）：请在已弹出的 Edge 窗口中完成安全验证，完成后工具会自动继续登录…",
                        }
                    )
                elif stage in ("2fa", "otp") and prompted != stage:
                    prompted = stage
                    self._reveal_browser_window("登录需要两步验证")
                    if stage == "2fa":
                        message = "需要两步验证：请在已弹出的 Edge 窗口中输入身份验证器的动态验证码，完成后工具会自动继续登录…"
                    else:
                        message = "需要邮箱验证码：请在已弹出的 Edge 窗口中输入发送到邮箱的验证码，完成后工具会自动继续登录…"
                    self.login_action.emit(
                        {"action": "login_prompt", "ok": True, "stage": stage, "message": message}
                    )
                elif stage == "error":
                    self._hide_browser_window()
                    log.info("软件内登录被拒绝（%s）", detail)
                    self.login_action.emit(
                        {"action": "password_login", "ok": False, "message": self._login_error_text(detail)}
                    )
                    return
                time.sleep(1.5)
            if self._stop_event.is_set():
                return
            fail(
                "登录未完成：等待超时。若 Edge 窗口中仍在要求验证，请完成后点击“检测登录状态”；自动登录容易被风控拦截，建议改用“普通 Edge 窗口登录（推荐）”。"
            )
        except ApiError as exc:
            fail(exc.message)
        except Exception as exc:
            log.warning("账号登录失败: %s", self._friendly_error(exc), exc_info=True)
            fail(f"登录失败：{self._friendly_error(exc)}")

    def _job_logout(self, payload: dict[str, Any]) -> None:
        try:
            if not self._browser_alive():
                self._restart_browser("退出登录前发现 Edge 窗口已关闭")
                if not self._browser_alive():
                    raise ApiError("browser", "Edge 窗口已被关闭，且自动重新启动失败。")
            if self._context is None:
                raise ApiError("browser", "浏览器尚未启动。")
            self._context.clear_cookies()
            self._settings.pop("last_login", None)
            self._write_settings()
            self._was_logged_in = False
            self._expired_notified = True
            self._close_login_page()
            self._public_token = None
            ready = self._goto_home()
            if ready:
                try:
                    self._check_login_internal(initial=False, emit=True)
                except ApiError:
                    self.login_changed.emit(parse_user_status(None))
            else:
                self.login_changed.emit(parse_user_status(None))
            self._hide_browser_window()
            self.login_action.emit(
                {
                    "action": "logout",
                    "ok": True,
                    "message": "已清除应用专用 Edge 配置中的登录会话。",
                }
            )
        except ApiError as exc:
            self.login_action.emit({"action": "logout", "ok": False, "message": exc.message})
        except Exception as exc:
            log.warning("退出登录失败: %s", exc, exc_info=True)
            self.login_action.emit({"action": "logout", "ok": False, "message": f"退出登录失败：{self._friendly_error(exc)}"})

    def _job_retry_ready(self, payload: dict[str, Any]) -> None:
        if not self._browser_alive():
            self._restart_browser("重试连接前发现 Edge 窗口已关闭")
        ready = self._goto_home()
        if ready:
            blocked_kind, message = None, ""
        else:
            blocked_kind, message = self._not_ready_info()
        self.browser_ready.emit(
            {
                "browser": "Microsoft Edge" if self._current_channel == "msedge" else "Google Chrome（备用）",
                "channel": self._current_channel,
                "profile": str(self._profile_dir),
                "blocked_kind": blocked_kind,
                "message": message,
            }
        )
        if ready:
            try:
                self._check_login_internal(initial=False, emit=True)
            except ApiError as exc:
                log.warning("重试后就绪但登录检测失败: %s", exc.message)

    # ------------------------------------------------------------------ 分页加载
    def _job_load_page(self, payload: dict[str, Any]) -> None:
        load_id = int(payload.get("load_id", -1))
        year_key = str(payload.get("year_key", "all"))
        page = int(payload.get("page", 1))
        per_page = int(payload.get("per_page", self.page_size))
        refresh = bool(payload.get("refresh", False))
        started = time.time()
        assert self._cache is not None

        if not self._is_active_load(load_id):
            return

        try:
            self._ensure_ready()
            # 每次加载前检查登录状态，以便发现会话失效。
            try:
                self._check_login_internal(initial=False, emit=True)
            except ApiError as exc:
                if exc.kind in ("challenge", "rate_limit", "forbidden", "browser", "network"):
                    raise
                log.warning("加载前登录检测失败（继续以公共接口加载）: %s", exc.message)

            if refresh:
                self._cache.clear_search_pages(year_key)

            from_cache = False
            cached_page = None
            if not refresh:
                cached_page = self._cache.get_search_page(
                    year_key, page, per_page, max_age=SEARCH_CACHE_TTL_SECONDS
                )
            if cached_page is not None:
                raw_items = list(cached_page.get("items") or [])
                total_count = cached_page.get("total_count")
                from_cache = True
            else:
                self.page_progress.emit(
                    {
                        "load_id": load_id,
                        "phase": "search",
                        "done": 0,
                        "total": 0,
                        "message": f"正在请求 ArtStation 搜索（第 {page} 页）…",
                    }
                )
                data = self._search_projects(year_key, page, per_page)
                raw_items = list(data.get("data") or [])
                total_count = data.get("total_count")
                self._cache.save_search_page(year_key, page, per_page, total_count, raw_items)

            if not self._is_active_load(load_id):
                return

            year = year_key_to_int(year_key)
            items: list[dict[str, Any]] = []
            seen_in_page: set[int] = set()
            filtered_count = 0
            failed_count = 0
            total_raw = len(raw_items)
            max_pages = API_MAX_PAGE_PRODUCT // per_page if per_page > 0 else 0
            api_limit_reached = page >= max_pages

            for idx, raw in enumerate(raw_items):
                if not self._is_active_load(load_id):
                    return
                if not isinstance(raw, dict):
                    continue
                if raw.get("is_adult_content") or raw.get("hide_as_adult"):
                    filtered_count += 1
                    continue
                base = parse_search_item(raw)
                if not base.id or not base.hash_id or base.id in seen_in_page:
                    continue
                seen_in_page.add(base.id)

                cached_project = None
                if not refresh:
                    cached_project = self._cache.get_project(base.id, max_age=DETAIL_CACHE_TTL_SECONDS)
                if cached_project is not None:
                    project = cached_project
                    if base.cover_url:
                        project.cover_url = base.cover_url
                    if base.title and base.title != "未知":
                        project.title = base.title
                    if base.author_name and base.author_name != "未知":
                        project.author_name = base.author_name
                    project.author_username = project.author_username or base.author_username
                    project.url = project.url or base.url
                else:
                    self.page_progress.emit(
                        {
                            "load_id": load_id,
                            "phase": "detail",
                            "done": idx,
                            "total": total_raw,
                            "message": f"正在获取作品详情 {idx + 1}/{total_raw}…",
                        }
                    )
                    try:
                        raw_detail = self._fetch_project_detail(base.hash_id)
                    except ApiError as exc:
                        if exc.kind in ("challenge", "rate_limit", "auth", "forbidden", "browser", "network"):
                            self.page_failed.emit(
                                {
                                    "load_id": load_id,
                                    "kind": exc.kind,
                                    "message": exc.message,
                                    "status": exc.status,
                                    "partial": items,
                                    "page": page,
                                    "year_key": year_key,
                                }
                            )
                            return
                        failed_count += 1
                        log.warning("跳过作品 %s：%s", base.hash_id, exc.message)
                        continue
                    project = parse_project_detail(raw_detail, base)
                    self._cache.save_project(project)

                if year is not None and project.published_year != year:
                    filtered_count += 1
                    continue

                item_dict = project.to_dict()
                items.append(item_dict)
                self.page_item.emit({"load_id": load_id, "project": item_dict})

            if not self._is_active_load(load_id):
                return

            has_more = bool(
                raw_items
                and len(raw_items) >= per_page
                and (total_count is None or page * per_page < int(total_count))
                and not api_limit_reached
            )
            if page >= max_pages:
                api_limit_reached = True
            elapsed = time.time() - started
            self.page_loaded.emit(
                {
                    "load_id": load_id,
                    "year_key": year_key,
                    "page": page,
                    "per_page": per_page,
                    "items": items,
                    "total_count": int(total_count) if total_count is not None else None,
                    "has_more": has_more,
                    "api_limit_reached": api_limit_reached,
                    "from_cache": from_cache,
                    "raw_count": total_raw,
                    "filtered_count": filtered_count,
                    "failed_count": failed_count,
                    "elapsed": elapsed,
                    "cancelled": False,
                    "cache_stats": self._cache.stats(),
                }
            )
        except ApiError as exc:
            self.page_failed.emit(
                {
                    "load_id": load_id,
                    "kind": exc.kind,
                    "message": exc.message,
                    "status": exc.status,
                    "partial": [],
                    "page": page,
                    "year_key": year_key,
                }
            )

    # ------------------------------------------------------------------ 详情
    def _job_load_detail(self, payload: dict[str, Any]) -> None:
        hash_id = str(payload.get("hash_id") or "")
        base_data = payload.get("project")
        base = Project.from_dict(base_data) if isinstance(base_data, dict) else None
        assert self._cache is not None
        cached = self._cache.get_project(base.id, max_age=DETAIL_CACHE_TTL_SECONDS) if base else None
        if cached is not None:
            self.detail_ready.emit({"project": cached.to_dict()})
            return
        raw = self._fetch_project_detail(hash_id)
        project = parse_project_detail(raw, base)
        self._cache.save_project(project)
        self.detail_ready.emit({"project": project.to_dict()})

    # ------------------------------------------------------------------ 图库图片
    def _job_download_gallery(self, payload: dict[str, Any]) -> None:
        hash_id = str(payload.get("hash_id") or "")
        artwork_url = str(payload.get("artwork_url") or "")
        urls = [str(u) for u in (payload.get("urls") or []) if u]
        unique_urls: list[str] = []
        for u in urls:
            if u not in unique_urls:
                unique_urls.append(u)

        cached = 0
        missing: list[str] = []
        for u in unique_urls:
            if image_cache_path(u).exists() and image_cache_path(u).stat().st_size > 100:
                cached += 1
            else:
                missing.append(u)

        if not missing:
            self.gallery_ready.emit(
                {
                    "hash_id": hash_id,
                    "downloaded": 0,
                    "missing": [],
                    "total": len(unique_urls),
                    "cached": cached,
                    "error_kind": None,
                }
            )
            return

        self._ensure_ready()
        if not artwork_url:
            artwork_url = f"{BASE_URL}/artwork/{hash_id}"

        target_by_path = {u.split("?")[0]: u for u in missing}
        target_set = set(missing)
        captured: dict[str, int] = {}
        total_missing = len(missing)

        def on_response(resp) -> None:
            try:
                url = resp.url or ""
                target_url = url if url in target_set else target_by_path.get(url.split("?")[0])
                if not target_url or target_url in captured:
                    return
                if resp.status != 200:
                    return
                content_type = (resp.headers.get("content-type") or "").lower()
                if not content_type.startswith("image/"):
                    return
                body = resp.body()
                if not body or len(body) < 100:
                    return
                path = image_cache_path(target_url)
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(body)
                tmp.replace(path)
                captured[target_url] = len(body)
                self.image_downloaded.emit(
                    {"url": target_url, "path": str(path), "ok": True, "hash_id": hash_id}
                )
                self.gallery_progress.emit(
                    {"hash_id": hash_id, "done": len(captured), "total": total_missing}
                )
            except Exception:
                log.warning("保存图库图片失败: %s", getattr(resp, "url", "?"), exc_info=True)

        if self._page is None:
            raise ApiError("browser", "浏览器页面尚未就绪。")
        self._page.on("response", on_response)
        frame_created = False
        try:
            self._page.evaluate(
                """
                (url) => {
                  const old = document.getElementById('__as_gallery_frame');
                  if (old) old.remove();
                  const f = document.createElement('iframe');
                  f.id = '__as_gallery_frame';
                  f.src = url;
                  f.setAttribute('aria-hidden', 'true');
                  f.style.cssText = 'position:fixed;left:-12000px;top:0;width:1200px;height:900px;border:0;opacity:0;pointer-events:none;';
                  document.body.appendChild(f);
                }
                """,
                artwork_url,
            )
            frame_created = True

            # 等待 iframe 文档加载
            deadline = time.time() + 12
            while time.time() < deadline and len(captured) < total_missing:
                if self._active_load_id is not None and not self._is_active_load(self._active_load_id):
                    # 分页加载优先：不要长时间占用工作线程
                    break
                try:
                    state = self._page.evaluate(
                        """() => {
                          const f = document.getElementById('__as_gallery_frame');
                          if (!f || !f.contentDocument) return 'none';
                          const d = f.contentDocument;
                          return d.readyState || 'loading';
                        }"""
                    )
                except Exception:
                    state = "none"
                if state == "complete":
                    break
                time.sleep(0.35)

            # 逐步滚动 iframe，触发懒加载图片
            idle_rounds = 0
            last_count = len(captured)
            scroll_deadline = time.time() + 14
            while time.time() < scroll_deadline and len(captured) < total_missing:
                if self._active_load_id is not None and not self._is_active_load(self._active_load_id):
                    break
                try:
                    self._page.evaluate(
                        """() => {
                          const f = document.getElementById('__as_gallery_frame');
                          if (f && f.contentWindow) f.contentWindow.scrollBy(0, 760);
                        }"""
                    )
                except Exception:
                    pass
                time.sleep(0.75)
                if len(captured) == last_count:
                    idle_rounds += 1
                    # 页面可能已到底部；连续几轮没有新图就提前结束
                    if idle_rounds >= 5:
                        break
                else:
                    idle_rounds = 0
                    last_count = len(captured)
        finally:
            if frame_created:
                try:
                    self._page.evaluate(
                        """() => { const f = document.getElementById('__as_gallery_frame'); if (f) f.remove(); }"""
                    )
                except Exception:
                    pass
            try:
                self._page.remove_listener("response", on_response)
            except Exception:
                pass

        remaining = [u for u in missing if u not in captured]
        self.gallery_ready.emit(
            {
                "hash_id": hash_id,
                "downloaded": len(captured),
                "missing": remaining,
                "total": len(unique_urls),
                "cached": cached,
                "error_kind": None if captured or not remaining else "image",
            }
        )
