"""界面端到端冒烟测试：真实 Edge 会话 + 真实 ArtStation 数据 + 截图。

运行方式（在项目根目录）：
    python tests/test_ui_smoke.py

流程：
1. 启动真实 MainWindow（默认当前年度），等待第 1 页加载完成，截图作品网格
2. 点击第一件作品进入详情页，等待全部公开图片加载完成，分屏截图详情页
3. 打开图片查看器，截图后关闭
4. 返回列表，截图
5. 打开登录对话框、429 访问限制提示框，截图后关闭
6. 点击“加载更多”加载第 2 页，截图底部

截图输出到 docs/screenshots/。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer, Qt  # noqa: E402
from PySide6.QtGui import QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import APP_QSS  # noqa: E402
import main as app_main  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setFont(QFont("Microsoft YaHei UI", 10))
app.setStyleSheet(APP_QSS)
app.setWindowIcon(app_main._make_icon())

window = MainWindow()
window.show()

state = {"stage": "boot", "started": time.time(), "errors": [], "gallery_ready": False}
shots: list[str] = []


def log(msg: str) -> None:
    print(f"[{time.time() - state['started']:6.1f}s] {msg}", flush=True)


def shot(widget, name: str) -> None:
    path = OUT / name
    widget.grab().save(str(path))
    shots.append(name)
    log(f"截图 {name}")


def later(ms: int, fn) -> None:
    QTimer.singleShot(ms, fn)


# ------------------------------------------------------------------ 阶段驱动
def on_page_loaded(d: dict) -> None:
    lid = d.get("load_id")
    log(f"page_loaded load_id={lid} items={len(d.get('items') or [])} from_cache={d.get('from_cache')} elapsed={d.get('elapsed'):.1f}s")
    if lid == 1 and state["stage"] == "wait_grid":
        state["stage"] = "grid_shots"
        later(3500, grid_shots)
    elif lid == 2 and state["stage"] == "wait_page2":
        state["stage"] = "page2_shots"
        later(3500, page2_shots)


def on_page_failed(d: dict) -> None:
    state["errors"].append(f"page_failed {d.get('kind')} {d.get('message')}")
    log(f"page_failed: {d}")
    finish()


def on_gallery_ready(d: dict) -> None:
    log(f"gallery_ready: downloaded={d.get('downloaded')} missing={len(d.get('missing') or [])} total={d.get('total')}")
    if state["stage"] == "wait_gallery":
        state["gallery_ready"] = True
        state["stage"] = "detail_shots"
        later(1800, detail_shots)


def grid_shots() -> None:
    shot(window, "01_grid.jpg")
    # 滚动到网格中部，检查卡片封面与文字
    sb = window.scroll.verticalScrollBar()
    sb.setValue(int(sb.maximum() * 0.45))
    later(900, lambda: (shot(window, "02_grid_middle.jpg"), start_detail()))


def start_detail() -> None:
    log(f"卡片数量={len(window.loaded_ids)}")
    cards = window.flow.findChildren(object)
    # 选第一件作品
    pid = next(iter(window.loaded_ids))
    project = window.projects_by_id[pid]
    state["stage"] = "wait_gallery"
    state["first_project"] = project
    log(f"打开详情: {project['title']} ({project['hash_id']}) 图片 {len(project.get('assets') or [])} 张")
    window.open_detail(project)
    dv = window.detail_view
    if not dv._missing:
        # 图片全部命中磁盘缓存，不会触发图库请求
        log("全部图片命中本地缓存，无需重新抓取")
        state["stage"] = "detail_shots"
        later(2000, detail_shots)


def detail_shots() -> None:
    dv = window.detail_view
    shot(window, "03_detail_top.jpg")
    sb = dv.scroll.verticalScrollBar()
    log(f"详情滚动范围 0..{sb.maximum()} 图片控件 {len(dv._image_widgets)} 个，缺失 {len(dv._missing)}")
    # 介绍与软件/标签区域
    sb.setValue(int(sb.maximum() * 0.18))
    later(700, lambda: (shot(window, "04_detail_desc.jpg"), detail_gallery_shots()))


def detail_gallery_shots() -> None:
    dv = window.detail_view
    sb = dv.scroll.verticalScrollBar()
    sb.setValue(int(sb.maximum() * 0.42))
    later(700, lambda: (shot(window, "05_detail_gallery.jpg"), detail_bottom()))


def detail_bottom() -> None:
    dv = window.detail_view
    sb = dv.scroll.verticalScrollBar()
    sb.setValue(sb.maximum())
    later(900, lambda: (shot(window, "06_detail_bottom.jpg"), open_viewer()))


def open_viewer() -> None:
    dv = window.detail_view
    url = next(iter(dv._image_widgets.keys()), None)
    if not url:
        log("没有可查看的图片")
        return after_viewer()
    state["stage"] = "viewer"

    def grab_modal() -> None:
        w = app.activeModalWidget()
        if w is not None:
            shot(w, "07_image_viewer.jpg")
            w.close()

    later(1400, grab_modal)
    dv._open_viewer(url)
    log("图片查看器已关闭")
    later(500, after_viewer)


def after_viewer() -> None:
    window.detail_view.back_btn.click()
    later(800, login_dialog_shot)


def login_dialog_shot() -> None:
    shot(window, "08_back_to_grid.jpg")
    window.show_login_dialog()
    later(700, grab_login)


def grab_login() -> None:
    if window.login_dialog is not None:
        shot(window.login_dialog, "09_login_dialog.jpg")
        window.login_dialog.close()
    later(500, notice_shot)


def notice_shot() -> None:
    window._show_access_dialog(
        "rate_limit",
        "ArtStation 提示请求过于频繁（HTTP 429）。已暂停加载，不会自动重试；请等待几分钟后再试。",
    )
    later(700, grab_notice)


def grab_notice() -> None:
    if window.notice_dialog is not None:
        shot(window.notice_dialog, "10_rate_limit_notice.jpg")
        window.notice_dialog.close()
    later(500, start_page2)


def start_page2() -> None:
    if not window.has_more:
        log("has_more=False，跳过第 2 页")
        finish()
        return
    state["stage"] = "wait_page2"
    log(f"点击加载更多：按钮文字={window.load_more_btn.text()!r}")
    window._on_load_more()
    later(400, lambda: shot(window, "11_loading_more.jpg"))


def page2_shots() -> None:
    sb = window.scroll.verticalScrollBar()
    sb.setValue(sb.maximum())
    later(1200, lambda: (shot(window, "12_grid_bottom.jpg"), finish()))


def finish() -> None:
    log(f"完成，截图 {len(shots)} 张，错误 {state['errors']}")
    window.close()
    later(300, app.quit)


window.worker.page_loaded.connect(on_page_loaded)
window.worker.page_failed.connect(on_page_failed)
window.worker.gallery_ready.connect(on_gallery_ready)

state["stage"] = "wait_grid"

timeout = QTimer()
timeout.setSingleShot(True)
timeout.timeout.connect(lambda: (state["errors"].append("超时"), finish()))
timeout.start(240_000)

rc = app.exec()
if state["errors"]:
    print("FAILED:", state["errors"])
    sys.exit(1)
print("UI_SMOKE_OK")
