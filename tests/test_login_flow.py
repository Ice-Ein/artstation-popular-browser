"""登录相关流程测试（真实 Edge 会话，不涉及任何账号密码）：

1. 游客模式启动：login_changed(logged_in=False)
2. 打开登录页（在 Edge 中新建标签页打开 /users/sign_in）
2b. 重新加载登录页（验证挂件空白/卡住时的重载入口）
3. 检测登录状态（游客）
4. 退出登录（清除应用专用 Edge 配置中的会话）
5. 登录失效提示：若本地记录曾登录但当前会话已失效，启动时发出 login_expired

运行方式：python tests/test_login_flow.py
"""
from __future__ import annotations

import json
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

app = QCoreApplication(sys.argv)
tmp = Path(tempfile.mkdtemp(prefix="as_login_"))
started = time.time()
results: list[str] = []


def log(msg: str) -> None:
    print(f"[{time.time() - started:5.1f}s] {msg}", flush=True)


def run_flow() -> int:
    settings = tmp / "settings.json"
    worker = BrowserWorker(db_path=tmp / "cache.sqlite3", settings_path=settings, search_interval=0.3, detail_interval=0.1)
    state = {"step": "boot", "login": None, "expired": False, "actions": []}

    def on_ready(d: dict) -> None:
        log(f"browser_ready blocked={d.get('blocked_kind')} browser={d.get('browser')}")
        if d.get("blocked_kind"):
            results.append(f"首页被拦截：{d.get('message')}")
            worker.stop()
            app.quit()
            return
        state["step"] = "open_login"
        worker.submit("open_login")

    def on_login_changed(status: dict) -> None:
        log(f"login_changed logged_in={status.get('logged_in')}")
        state["login"] = status

    def on_login_expired(d: dict) -> None:
        log(f"login_expired: {d.get('message')}")
        state["expired"] = True

    def on_action(d: dict) -> None:
        action, ok = d.get("action"), d.get("ok")
        log(f"login_action {action} ok={ok} msg={str(d.get('message'))[:60]}")
        state["actions"].append(d)
        if action == "open_login":
            if not ok:
                results.append(f"打开登录页失败：{d.get('message')}")
                worker.stop()
                app.quit()
                return
            state["opened"] = state.get("opened", 0) + 1
            if state["opened"] == 1:
                # 首次打开后验证“重新加载登录页”任务（对应验证挂件空白时的重载入口）
                state["step"] = "reload_login"
                worker.submit("reload_login", reload=True)
            else:
                state["step"] = "check_login"
                worker.submit("check_login")
        elif action == "check_login":
            if not ok:
                results.append(f"检测登录失败：{d.get('message')}")
                worker.stop()
                app.quit()
                return
            status = d.get("status") or {}
            if status.get("logged_in") is not False:
                # 若用户此前已在该 Edge 配置中登录，则按已登录处理，跳过退出测试
                log("当前 Edge 配置处于已登录状态，跳过 logout 步骤")
                worker.stop()
                app.quit()
                return
            state["step"] = "logout"
            worker.submit("logout")
        elif action == "logout":
            if not ok:
                results.append(f"退出登录失败：{d.get('message')}")
            worker.stop()
            app.quit()

    worker.browser_ready.connect(on_ready)
    worker.browser_failed.connect(lambda m: (results.append(f"browser_failed: {m}"), worker.stop(), app.quit()))
    worker.login_changed.connect(on_login_changed)
    worker.login_expired.connect(on_login_expired)
    worker.login_action.connect(on_action)

    QTimer.singleShot(120_000, lambda: (results.append("流程 1 超时"), worker.stop(), app.quit()))
    worker.start()
    app.exec()
    worker.wait(15000)

    if state["login"] is None:
        results.append("流程 1 未收到 login_changed")
    elif state["login"].get("logged_in") is not False:
        results.append("流程 1 预期游客状态，但检测为已登录")
    if state["expired"]:
        results.append("流程 1 不应触发 login_expired")
    if not any(a.get("action") == "open_login" and a.get("ok") for a in state["actions"]):
        results.append("流程 1 未成功打开登录页")
    if state.get("opened", 0) < 2:
        results.append("流程 1 未成功重新加载登录页")
    if not any("重新加载" in str(a.get("message", "")) for a in state["actions"]):
        results.append("流程 1 未收到重新加载登录页的提示")
    if not any(a.get("action") == "check_login" and a.get("ok") for a in state["actions"]):
        results.append("流程 1 未成功检测登录状态")
    if not any(a.get("action") == "logout" and a.get("ok") for a in state["actions"]):
        results.append("流程 1 未成功退出登录")
    if settings.exists():
        data = json.loads(settings.read_text(encoding="utf-8"))
        if data.get("last_login"):
            results.append("流程 1 退出后 settings 仍残留 last_login")
    return 0


def run_expired_flow() -> None:
    settings = tmp / "settings_expired.json"
    settings.write_text(
        json.dumps({"last_login": {"id": 123, "username": "demo", "full_name": "Demo User"}}),
        encoding="utf-8",
    )
    worker = BrowserWorker(db_path=tmp / "cache.sqlite3", settings_path=settings, search_interval=0.3, detail_interval=0.1)
    state = {"expired": False, "login": None}

    def on_changed(status: dict) -> None:
        state["login"] = status
        log(f"[失效流程] login_changed logged_in={status.get('logged_in')}")

    def on_expired(d: dict) -> None:
        state["expired"] = True
        log(f"[失效流程] login_expired: {d.get('message')}")
        worker.stop()
        app.quit()

    worker.login_changed.connect(on_changed)
    worker.login_expired.connect(on_expired)
    worker.browser_failed.connect(lambda m: (results.append(f"browser_failed: {m}"), worker.stop(), app.quit()))
    QTimer.singleShot(60_000, lambda: (worker.stop(), app.quit()))
    worker.start()
    app.exec()
    worker.wait(15000)
    if not state["expired"]:
        results.append("流程 2 未在会话失效时发出 login_expired")
    if state["login"] and state["login"].get("logged_in"):
        results.append("流程 2 预期游客状态")
    if settings.exists() and json.loads(settings.read_text(encoding="utf-8")).get("last_login"):
        results.append("流程 2 失效后 settings 仍残留 last_login")


try:
    run_flow()
    run_expired_flow()
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if results:
    print("\nFAILED:", "；".join(results))
    sys.exit(1)
print("\nLOGIN_FLOW_OK")
