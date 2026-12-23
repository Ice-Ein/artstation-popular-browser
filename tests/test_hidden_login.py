"""后台隐藏运行 + 软件内账号登录（不涉及真实账号密码）测试。

验证内容（真实 Edge + 真实 ArtStation，全部使用临时配置目录，不影响 data/msedge_profile）：
1. 启动后 Edge 窗口处于隐藏/屏幕外状态（用户看不到窗口）；
2. 隐藏状态下可正常加载搜索页与作品详情（后台浏览可用）；
3. 软件内登录：邮箱格式校验（不发请求）；
4. 软件内登录：提交错误账号后 ArtStation 弹出人机验证 → 工具自动恢复并显示 Edge 窗口 + 提示；
5. 等待超时后返回失败提示，不谎报成功；
6. 退出登录后窗口重新隐藏。

运行方式：python tests/test_hidden_login.py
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

from app import window_control  # noqa: E402
from app.browser_worker import BrowserWorker  # noqa: E402

app = QCoreApplication(sys.argv)
tmp = Path(tempfile.mkdtemp(prefix="as_hidden_"))
started = time.time()
results: list[str] = []


def log(msg: str) -> None:
    print(f"[{time.time() - started:5.1f}s] {msg}", flush=True)


def own_main_window():
    """本次临时配置目录的 Edge 主窗口：(hwnd, pid, left, top, right, bottom, visible) 或 None。"""
    cmd = (
        "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{tmp.name}*msedge_profile*' }} | Select-Object -ExpandProperty ProcessId"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=40)
    pids = {int(x) for x in out.stdout.split() if x.strip().isdigit()}
    wins = [
        w
        for w in window_control._iter_browser_windows()
        if w[1] in pids and (w[4] - w[2]) > 600 and (w[5] - w[3]) > 400
    ]
    return wins[0] if wins else None


def run_flow() -> None:
    worker = BrowserWorker(
        db_path=tmp / "cache.sqlite3",
        settings_path=tmp / "settings.json",
        search_interval=0.3,
        detail_interval=0.1,
        page_size=3,
        hidden_window=True,
        profile_root=tmp / "profiles",
        login_timeout=18.0,
    )
    state: dict = {
        "step": "boot",
        "prompts": [],
        "login_actions": [],
        "hidden_at_start": None,
        "visible_after_challenge": None,
        "hidden_after_logout": None,
        "items": None,
        "hwnd": None,
        "env_challenged": False,
    }

    def on_ready(d: dict) -> None:
        log(f"browser_ready blocked={d.get('blocked_kind')} browser={d.get('browser')}")
        if d.get("blocked_kind"):
            results.append(f"启动被拦截：{d.get('message')}")
            worker.stop()
            app.quit()
            return
        win = own_main_window()
        state["hidden_at_start"] = bool(win) and (not win[6]) and win[2] <= -30000
        log(f"启动后窗口隐藏={state['hidden_at_start']} win={win}")
        state["step"] = "load"
        worker.submit_load(1, year_key="2026", page=1, per_page=3, refresh=False)

    def on_page_loaded(d: dict) -> None:
        if state["step"] != "load":
            return
        state["items"] = len(d.get("items") or [])
        log(f"隐藏状态加载完成：items={state['items']} from_cache={d.get('from_cache')}")
        state["step"] = "login_bad_format"
        worker.submit("password_login", email="not-an-email", password="x")

    def on_page_failed(d: dict) -> None:
        if state["step"] == "load":
            results.append(f"隐藏状态加载失败：{d.get('kind')} {d.get('message')}")
            worker.stop()
            app.quit()

    def on_login_action(d: dict) -> None:
        action = d.get("action")
        log(f"login_action action={action} ok={d.get('ok')} stage={d.get('stage')} msg={str(d.get('message'))[:70]}")
        state["login_actions"].append(d)
        if action == "login_prompt":
            state["prompts"].append(d)
            if d.get("stage") == "page_challenge":
                # 站点对本机 IP 临时加严：打开登录页就要求 Cloudflare 验证（自动化测试无法完成），记为环境拦截
                state["env_challenged"] = True
            if d.get("stage") == "challenge":
                time.sleep(0.5)
                win = own_main_window()
                state["visible_after_challenge"] = bool(win) and win[6] and win[2] > -1000 and win[3] > -1000
                log(f"人机验证提示后窗口可见={state['visible_after_challenge']} win={win}")
            return
        if action == "password_login":
            if state["step"] == "login_bad_format":
                if d.get("ok"):
                    results.append("邮箱格式错误时不应提交登录")
                state["step"] = "login_dummy"
                # 无效的占位账号：只用于触发 ArtStation 的人机验证，不涉及任何真实账号
                worker.submit("password_login", email="probe-invalid-9f3a2c@example.invalid", password="not-a-real-password-123")
            elif state["step"] == "login_dummy":
                if d.get("ok"):
                    results.append("占位错误账号不应登录成功")
                if not state["env_challenged"] and not any(p.get("stage") == "challenge" for p in state["prompts"]):
                    results.append("未检测到登录人机验证（challenge）提示")
                if state["env_challenged"]:
                    log("环境拦截：登录页直接出现 Cloudflare 验证（非软件内登录表单阶段），跳过 challenge 断言")
                state["step"] = "logout"
                worker.submit("logout")
        elif action == "logout":
            if not d.get("ok"):
                results.append(f"退出登录失败：{d.get('message')}")
            time.sleep(0.6)
            win = own_main_window()
            state["hidden_after_logout"] = (win is None) or (not win[6])
            log(f"退出登录后窗口隐藏={state['hidden_after_logout']} win={win}")
            worker.stop()
            app.quit()

    worker.browser_ready.connect(on_ready)
    worker.browser_failed.connect(lambda m: (results.append(f"browser_failed: {m}"), worker.stop(), app.quit()))
    worker.page_loaded.connect(on_page_loaded)
    worker.page_failed.connect(on_page_failed)
    worker.login_action.connect(on_login_action)

    QTimer.singleShot(180_000, lambda: (results.append("流程超时"), worker.stop(), app.quit()))
    worker.start()
    app.exec()
    worker.wait(15000)

    if state["hidden_at_start"] is not True:
        results.append("启动后 Edge 窗口没有被隐藏")
    if state["items"] is None or state["items"] <= 0:
        results.append(f"隐藏状态未加载到作品（items={state['items']}）")
    if not any(a.get("action") == "password_login" and not a.get("ok") for a in state["login_actions"]):
        results.append("未收到邮箱格式校验/登录失败的 password_login 结果")
    if not state["env_challenged"]:
        if not any(p.get("stage") == "submitting" for p in state["prompts"]):
            results.append("未收到后台提交登录的阶段性提示")
        if state["visible_after_challenge"] is not True:
            results.append("登录遇到人机验证时没有自动显示 Edge 窗口")
        if not any(a.get("action") == "password_login" and not a.get("ok") and "超时" in str(a.get("message")) for a in state["login_actions"]):
            results.append("占位账号未按预期等待超时失败")
    if state["hidden_after_logout"] is not True:
        results.append("退出登录后 Edge 窗口没有重新隐藏")


try:
    run_flow()
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if results:
    print("\nFAILED:", "；".join(results))
    sys.exit(1)
print("\nHIDDEN_LOGIN_OK")
