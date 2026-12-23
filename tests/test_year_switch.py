"""界面年份切换与刷新测试（真实 Edge 会话 + 真实 ArtStation 数据）：

1. 默认当前年度（缓存命中）
2. 切换到上一年度：真实请求搜索 + 详情，校验发布时间年份与点赞降序
3. 切换到“全部年份”：校验点赞降序
4. 切回当前年度：缓存命中
5. 点击“刷新”：清除当前年度搜索页缓存并重新抓取第 1 页

运行方式：python tests/test_year_switch.py
截图输出到 docs/screenshots/。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import APP_QSS  # noqa: E402
import main as app_main  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
CURRENT = time.localtime().tm_year
PREV = CURRENT - 1

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setFont(QFont("Microsoft YaHei UI", 10))
app.setStyleSheet(APP_QSS)
app.setWindowIcon(app_main._make_icon())
window = MainWindow()
window.show()

state = {"stage": "wait_current", "errors": [], "started": time.time(), "loads": 0}


def log(msg: str) -> None:
    print(f"[{time.time() - state['started']:6.1f}s] {msg}", flush=True)


def later(ms: int, fn) -> None:
    QTimer.singleShot(ms, fn)


def select_year(key: str) -> None:
    idx = window.year_combo.findData(key)
    log(f"切换年份 -> {key}（index={idx}）")
    window.year_combo.setCurrentIndex(idx)


def validate(items: list[dict], year: int | None, label: str) -> None:
    if not items:
        state["errors"].append(f"{label} 没有作品")
        return
    likes = [p.get("likes_count") for p in items]
    log(f"{label}: {len(items)} 件，点赞 {likes[:6]} … {likes[-3:]}")
    if any(not isinstance(x, int) for x in likes) or likes != sorted(likes, reverse=True):
        state["errors"].append(f"{label} 点赞数未降序：{likes}")
    if year is not None:
        bad = [p for p in items if not str(p.get("published_at") or "").startswith(f"{year}-")]
        if bad:
            state["errors"].append(f"{label} 出现非 {year} 年作品：{[p.get('published_at') for p in bad][:3]}")
    else:
        years = sorted({str(p.get("published_at") or "")[:4] for p in items})
        log(f"{label}: 覆盖年份 {years[0]}–{years[-1]}")
        if len(years) < 2:
            state["errors"].append(f"{label} 全部年份结果只覆盖 {years}")
    first = items[0]
    log(f"{label} 首条: {first['title']} | {first['author_name']} | 赞 {first['likes_count']} | 发布 {first['published_at']}")


def on_page_loaded(d: dict) -> None:
    stage = state["stage"]
    year_key = d.get("year_key")
    items = d.get("items") or []
    log(f"page_loaded stage={stage} year={year_key} items={len(items)} from_cache={d.get('from_cache')} elapsed={d.get('elapsed'):.1f}s")
    if stage == "wait_current":
        validate(items, CURRENT, f"{CURRENT} 年")
        state["stage"] = "wait_prev"
        select_year(str(PREV))
    elif stage == "wait_prev":
        if year_key != str(PREV):
            return
        validate(items, PREV, f"{PREV} 年")
        state["stage"] = "shot_prev"
        later(2500, lambda: (window.grab().save(str(OUT / "13_year_prev.jpg")), log("截图 13_year_prev.jpg"), go_all()))
    elif stage == "wait_all":
        if year_key != "all":
            return
        validate(items, None, "全部年份")
        state["stage"] = "shot_all"
        later(2500, lambda: (window.grab().save(str(OUT / "14_all_years.jpg")), log("截图 14_all_years.jpg"), go_current()))
    elif stage == "wait_back":
        if year_key != str(CURRENT):
            return
        validate(items, CURRENT, f"切回 {CURRENT} 年")
        if not d.get("from_cache"):
            state["errors"].append("切回已加载过的年度未命中缓存")
        state["stage"] = "wait_refresh"
        later(500, do_refresh)
    elif stage == "wait_refresh":
        validate(items, CURRENT, "刷新后")
        if d.get("from_cache"):
            state["errors"].append("刷新后仍标记为来自缓存")
        state["stage"] = "shot_refresh"
        later(2500, lambda: (window.grab().save(str(OUT / "15_after_refresh.jpg")), log("截图 15_after_refresh.jpg"), finish()))


def on_page_failed(d: dict) -> None:
    state["errors"].append(f"page_failed {d.get('kind')}: {d.get('message')}")
    log(f"page_failed: {d}")
    finish()


def go_all() -> None:
    state["stage"] = "wait_all"
    select_year("all")


def go_current() -> None:
    state["stage"] = "wait_back"
    select_year(str(CURRENT))


def do_refresh() -> None:
    log("点击刷新")
    window.refresh_btn.click()


def finish() -> None:
    log(f"完成，错误：{state['errors']}")
    window.close()
    later(300, app.quit)


window.worker.page_loaded.connect(on_page_loaded)
window.worker.page_failed.connect(on_page_failed)

_orig_start_load = window.start_load


def _logged_start_load(page, reset=False, refresh=False):
    log(f"start_load(page={page}, reset={reset}, refresh={refresh}) year_key={window.current_year_key}")
    return _orig_start_load(page, reset=reset, refresh=refresh)


window.start_load = _logged_start_load
window.year_combo.currentIndexChanged.connect(
    lambda i: log(f"combo indexChanged {i} data={window.year_combo.itemData(i)!r} year_key={window.current_year_key}")
)
QTimer.singleShot(420_000, lambda: (state["errors"].append(f"超时（阶段 {state['stage']}）"), finish()))
app.exec()
if state["errors"]:
    print("FAILED:", state["errors"])
    sys.exit(1)
print("YEAR_SWITCH_OK")
