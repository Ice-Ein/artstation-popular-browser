"""Edge 窗口被关闭后的自动恢复测试（真实 Edge 会话）：

1. 启动工作线程，打开 Edge 登录页成功
2. 模拟用户关闭工具打开的 Edge 窗口（结束命令行包含 msedge_profile 的 Edge 进程）
3. 再次点击“打开 Edge 登录页”：工作线程应自动重启 Edge（同一配置目录）并成功打开登录页
4. 继续检测登录状态、加载一页作品，确认重启后接口与登录态正常

注意：本测试只会结束使用应用专用配置目录 data/msedge_profile 的 Edge 进程，不会影响系统默认配置的 Edge。
运行方式：python tests/test_browser_recovery.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication, QTimer  # noqa: E402

from app.browser_worker import BrowserWorker  # noqa: E402

YEAR = str(time.localtime().tm_year)
app = QCoreApplication(sys.argv)
tmp = Path(tempfile.mkdtemp(prefix="as_recover_"))
started = time.time()
failures: list[str] = []


def log(msg: str) -> None:
    print(f"[{time.time() - started:5.1f}s] {msg}", flush=True)


def kill_app_edge() -> None:
    cmd = (
        "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
        "Where-Object { $_.CommandLine -like '*msedge_profile*' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, timeout=40)


worker = BrowserWorker(db_path=tmp / "cache.sqlite3", settings_path=tmp / "settings.json", search_interval=0.3, detail_interval=0.1)
state = {"step": "boot", "open_login_ok": 0}


def finish() -> None:
    worker.stop()
    worker.wait(15000)
    shutil.rmtree(tmp, ignore_errors=True)
    if failures:
        print("\nFAILED:", "；".join(failures))
        sys.exit(1)
    print("\nBROWSER_RECOVERY_OK")
    app.exit(0)


def on_ready(d: dict) -> None:
    log(f"browser_ready blocked={d.get('blocked_kind')}")
    if d.get("blocked_kind"):
        failures.append(f"首页被拦截：{d.get('message')}")
        finish()
        return
    state["step"] = "open_login_1"
    worker.submit("open_login")


def on_action(d: dict) -> None:
    action, ok = d.get("action"), d.get("ok")
    step = state["step"]
    log(f"login_action {action} ok={ok} msg={str(d.get('message'))[:70]}")
    if step == "open_login_1" and action == "open_login":
        if not ok:
            failures.append(f"首次打开登录页失败：{d.get('message')}")
            finish()
            return
        state["open_login_ok"] += 1
        state["step"] = "killing"
        log("模拟用户关闭工具打开的 Edge 窗口（仅结束 msedge_profile 进程）…")
        kill_app_edge()

        def reopen() -> None:
            state["step"] = "open_login_2"
            worker.submit("open_login")

        QTimer.singleShot(2500, reopen)
    elif step == "open_login_2" and action == "open_login":
        if not ok:
            failures.append(f"Edge 被关闭后重新打开登录页失败：{d.get('message')}")
            finish()
            return
        state["open_login_ok"] += 1
        log("Edge 已自动重启并重新打开登录页")
        state["step"] = "check_login"
        worker.submit("check_login")
    elif step == "check_login" and action == "check_login":
        if not ok:
            failures.append(f"重启后检测登录状态失败：{d.get('message')}")
            finish()
            return
        state["step"] = "load_page"
        worker.submit_load(1, year_key=YEAR, page=1, per_page=6, refresh=False)
    elif action == "open_login" and not ok:
        failures.append(f"打开登录页失败：{d.get('message')}")
        finish()


def on_loaded(d: dict) -> None:
    if state["step"] != "load_page":
        return
    items = d.get("items") or []
    log(f"重启后加载作品：{len(items)} 件，from_cache={d.get('from_cache')}")
    if not items:
        failures.append("重启后加载作品为空")
    else:
        likes = [p.get("likes_count") for p in items]
        log(f"点赞：{likes}")
        if any(not isinstance(x, int) for x in likes) or likes != sorted(likes, reverse=True):
            failures.append(f"点赞未降序：{likes}")
    finish()


worker.browser_ready.connect(on_ready)
worker.browser_failed.connect(lambda m: (failures.append(f"browser_failed: {m}"), finish()))
worker.login_action.connect(on_action)
worker.page_loaded.connect(on_loaded)
worker.page_failed.connect(lambda d: (failures.append(f"page_failed {d.get('kind')}: {d.get('message')}"), finish()))
QTimer.singleShot(180_000, lambda: (failures.append(f"超时（阶段 {state['step']}）"), finish()))
worker.start()
app.exec()
