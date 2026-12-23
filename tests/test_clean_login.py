"""普通 Edge 窗口登录（推荐方式）测试（真实 Edge，临时配置目录，不涉及真实账号密码）。

验证内容：
1. 启动后后台 Edge 窗口处于隐藏状态；
2. 点击“普通 Edge 窗口登录”：后台自动化 Edge 被关闭，改用同一配置目录启动一个普通的 Edge 窗口（可见、命令行无自动化/调试参数）；
3. “登录完成，检测并接管”：登录窗口被关闭，后台隐藏 Edge 重新接管并检测登录状态（未登录时正确返回失败，不谎报成功）；
4. 用户自己关闭普通 Edge 窗口：同样自动接管并检测；
5. 接管后后台 Edge 窗口重新处于隐藏状态。

运行方式：python tests/test_clean_login.py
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
tmp = Path(tempfile.mkdtemp(prefix="as_clean_"))
started = time.time()
results: list[str] = []


def log(msg: str) -> None:
    print(f"[{time.time() - started:5.1f}s] {msg}", flush=True)


def profile_pids() -> list[int]:
    """使用本次临时配置目录的 msedge/chrome 进程。"""
    cmd = (
        "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') "
        f"-and $_.CommandLine -like '*{tmp.name}*msedge_profile*' }} | Select-Object -ExpandProperty ProcessId"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=40)
    return [int(x) for x in out.stdout.split() if x.strip().isdigit()]


def clean_window_cmdline() -> list[str]:
    cmd = (
        "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') "
        f"-and $_.CommandLine -like '*{tmp.name}*msedge_profile*' -and $_.CommandLine -notlike '*--type=*' }} | "
        "ForEach-Object { $_.CommandLine }"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=40)
    return [line.strip() for line in out.stdout.splitlines() if line.strip()]


def kill_clean_window() -> None:
    cmd = (
        "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'msedge.exe' -or $_.Name -eq 'chrome.exe') "
        f"-and $_.CommandLine -like '*{tmp.name}*msedge_profile*' }} | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, timeout=40)


def run_flow() -> None:
    worker = BrowserWorker(
        db_path=tmp / "cache.sqlite3",
        settings_path=tmp / "settings.json",
        hidden_window=True,
        profile_root=tmp / "profiles",
        login_timeout=20.0,
    )
    state: dict = {
        "step": "boot",
        "round": 0,
        "hidden_at_start": None,
        "clean_window_seen": None,
        "clean_cmdline_ok": None,
        "hidden_after_takeover": None,
        "results": [],
    }

    def on_ready(d: dict) -> None:
        log(f"browser_ready blocked={d.get('blocked_kind')}")
        if d.get("blocked_kind"):
            results.append(f"启动被拦截：{d.get('message')}")
            worker.stop()
            app.quit()
            return
        pid_set = set(profile_pids())
        ours = [w for w in window_control._iter_browser_windows() if w[1] in pid_set and (w[4] - w[2]) > 300]
        state["hidden_at_start"] = bool(ours) and all(w[2] <= -30000 and not w[6] for w in ours)
        log(f"启动后窗口隐藏={state['hidden_at_start']}（本配置窗口数={len(ours)}）")
        state["step"] = "browser_login"
        state["round"] = 1
        worker.submit("browser_login")

    def on_action(d: dict) -> None:
        action, ok = d.get("action"), d.get("ok")
        log(f"login_action action={action} ok={ok} stage={d.get('stage')} msg={str(d.get('message'))[:60]}")
        if action == "login_prompt" and d.get("stage") == "clean_window":
            time.sleep(1.5)
            pids = profile_pids()
            cmdlines = clean_window_cmdline()
            joined = " ".join(cmdlines)
            pid_set = set(pids)
            ours = [w for w in window_control._iter_browser_windows() if w[1] in pid_set and (w[4] - w[2]) > 300]
            onscreen = [w for w in ours if w[6] and w[2] > -1000 and w[3] > -1000]
            offscreen_ours = [w for w in ours if w[2] <= -30000 and not w[6]]
            state["clean_window_seen"] = bool(pids) and bool(onscreen) and not offscreen_ours
            state["clean_cmdline_ok"] = bool(cmdlines) and (
                "--remote-debugging-port" not in joined and "--enable-automation" not in joined
            )
            log(
                f"普通窗口进程数={len(pids)} 屏幕内可见窗口={len(onscreen)} 后台屏幕外窗口={len(offscreen_ours)} "
                f"命令行无自动化参数={state['clean_cmdline_ok']} round={state['round']}"
            )
            if state["round"] == 1:
                # 模拟用户点击“登录完成，检测并接管”
                worker.request_finish_clean_login()
            else:
                # 模拟用户自己关闭普通 Edge 窗口
                kill_clean_window()
            return
        if action == "browser_login":
            state["results"].append(d)
            if ok:
                results.append("未登录的临时配置不应检测为已登录")
                worker.stop()
                app.quit()
                return
            time.sleep(0.8)
            pid_set = set(profile_pids())
            ours = [w for w in window_control._iter_browser_windows() if w[1] in pid_set and (w[4] - w[2]) > 300]
            # 隐藏 = 所有主窗口都不可见（可能仍保留屏幕内坐标，但已 SW_HIDE，不在桌面/任务栏出现）
            hidden = bool(ours) and all(not w[6] for w in ours)
            log(f"接管后后台窗口隐藏={hidden}（本配置窗口数={len(ours)}） {'' if hidden else ours}")
            if state["round"] == 1:
                state["hidden_after_takeover"] = hidden
                state["round"] = 2
                state["step"] = "browser_login"
                worker.submit("browser_login")
            else:
                state["hidden_after_takeover"] = state["hidden_after_takeover"] and hidden
                worker.stop()
                app.quit()

    worker.browser_ready.connect(on_ready)
    worker.browser_failed.connect(lambda m: (results.append(f"browser_failed: {m}"), worker.stop(), app.quit()))
    worker.login_action.connect(on_action)

    QTimer.singleShot(180_000, lambda: (results.append("流程超时"), worker.stop(), app.quit()))
    worker.start()
    app.exec()
    worker.wait(15000)
    log(
        f"汇总：hidden_at_start={state['hidden_at_start']} clean_window_seen={state['clean_window_seen']} "
        f"clean_cmdline_ok={state['clean_cmdline_ok']} hidden_after_takeover={state['hidden_after_takeover']} "
        f"results={len(state['results'])}"
    )

    if state["hidden_at_start"] is not True:
        results.append("启动后 Edge 窗口没有被隐藏")
    if state["clean_window_seen"] is not True:
        results.append("点击普通窗口登录后，没有用同一配置目录打开可见的普通 Edge 窗口（或后台自动化窗口未关闭）")
    if state["clean_cmdline_ok"] is not True:
        results.append("普通登录窗口的命令行包含自动化/调试参数或未启动")
    if len(state["results"]) != 2:
        results.append(f"两次普通窗口登录应各返回一次失败结果，实际 {len(state['results'])}")
    if not any("未检测到登录状态" in str(x.get("message")) for x in state["results"]):
        results.append("未登录时未返回“未检测到登录状态”提示")
    if state["hidden_after_takeover"] is not True:
        results.append("接管后后台 Edge 窗口没有重新隐藏")
    if profile_pids():
        results.append("测试结束后仍有临时配置目录的浏览器进程残留")


try:
    run_flow()
finally:
    kill_clean_window()
    shutil.rmtree(tmp, ignore_errors=True)

if results:
    print("\nFAILED:", "；".join(results))
    sys.exit(1)
print("\nCLEAN_LOGIN_OK")
