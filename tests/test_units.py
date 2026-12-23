"""单元测试：字段解析、HTML 清理、错误映射、缓存读写（不访问网络）。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication(sys.argv)

from app.browser_worker import ApiError, BrowserWorker, _looks_like_challenge  # noqa: E402
from app.cache import Cache  # noqa: E402
from app.models import (  # noqa: E402
    Project,
    fmt_count,
    fmt_date,
    parse_project_detail,
    parse_search_item,
    parse_user_status,
    sanitize_description_html,
    search_date_range,
    year_key_to_int,
    year_options,
)

failures: list[str] = []


def check(cond: bool, message: str) -> None:
    if not cond:
        failures.append(message)


# ------------------------------------------------------------------ 错误映射
def test_parse_response() -> None:
    w = BrowserWorker()
    cases = [
        ({"status": 429, "text": "Too Many Requests"}, "rate_limit"),
        ({"status": 403, "text": "<html><title>Just a moment...</title>Checking your browser</html>"}, "challenge"),
        ({"status": 403, "text": "AccessDenied"}, "forbidden"),
        ({"status": 412, "text": "Invalid CSRF Token"}, "csrf"),
        ({"status": 401, "text": "Unauthorized"}, "auth"),
        ({"status": 404, "text": "Not found"}, "not_found"),
        ({"status": 400, "text": '{"message":"product of page and per_page should be <= 10000","code":"page"}'}, "api_limit"),
        ({"status": 503, "text": "Service Unavailable"}, "api"),
        ({"status": -1, "text": "Failed to fetch"}, "browser"),
    ]
    for res, expected in cases:
        try:
            w._parse_response(res, "测试")
            failures.append(f"状态 {res['status']} 未抛出 ApiError（预期 {expected}）")
        except ApiError as exc:
            check(exc.kind == expected, f"状态 {res['status']} 映射为 {exc.kind}，预期 {expected}")
    data = w._parse_response({"status": 200, "text": '{"ok": 1}'}, "测试")
    check(data == {"ok": 1}, "200 响应未正确解析 JSON")
    check(_looks_like_challenge("Attention Required! | Cloudflare"), "挑战页关键字未识别")
    check(
        _looks_like_challenge("One more step\nPlease complete a security check to continue\nSession ID: abc IP Address: 1.2.3.4"),
        "Cloudflare 新版 “One more step” 验证页未识别",
    )
    check(
        _looks_like_challenge("Verify you are human by completing the action below. cf-turnstile"),
        "Turnstile 验证页未识别",
    )
    check(
        not _looks_like_challenge(
            "Explore Learn Shop Find a Job Hire Sign up Sign In Join the leading showcase platform for art and design."
        ),
        "正常首页文本被误判为挑战页",
    )
    check(not _looks_like_challenge('{"id": 1}'), "正常 JSON 被误判为挑战页")


# ------------------------------------------------------------------ 登录状态解析
def test_user_status() -> None:
    guest = parse_user_status({"csrf_token": "abc", "beta_access": True, "id": None})
    check(guest["logged_in"] is False, "无 id 时应为游客")
    guest2 = parse_user_status(None)
    check(guest2["logged_in"] is False, "None 时应为游客")
    user = parse_user_status({"id": 42, "username": "alice", "full_name": "Alice Wang"})
    check(user["logged_in"] is True and user["display_name"] == "Alice Wang", "顶层用户信息解析失败")
    nested = parse_user_status({"user": {"id": 7, "username": "bob", "full_name": ""}})
    check(nested["logged_in"] is True and nested["display_name"] == "bob", "嵌套 user 字段解析失败")
    no_name = parse_user_status({"id": 9})
    check(no_name["logged_in"] is True and no_name["display_name"] == "已登录用户", "缺省显示名不正确")


# ------------------------------------------------------------------ 年份与时间
def test_years() -> None:
    now = 2026
    opts = year_options(now)
    check(opts[0][1] == "2026" and "当前" in opts[0][0], "默认年份应为当前年度")
    check(opts[-1] == ("全部年份", "all"), "最后一项应为全部年份")
    check(len(opts) == now - 2000 + 2, f"年份选项数量异常：{len(opts)}")
    rng = search_date_range(2026)
    check(len(rng) == 2 and rng[0] < rng[1], "date_range 时间戳不合法")
    check(rng[0] < search_date_range(2026)[1], "date_range 顺序错误")
    check(year_key_to_int("all") is None and year_key_to_int("2025") == 2025, "year_key_to_int 错误")
    check(fmt_count(None) == "未知" and fmt_count(1234567) == "1,234,567", "fmt_count 错误")
    check(fmt_date("2026-02-10T07:24:22.584-06:00") == "2026-02-10", "fmt_date 错误")
    check(fmt_date(None) == "未知" and fmt_date("bad") == "未知", "fmt_date 异常输入应返回未知")


# ------------------------------------------------------------------ 详情解析
def test_detail_parsing() -> None:
    raw_search = {
        "id": 100,
        "hash_id": "AbCdEf",
        "url": "https://www.artstation.com/artwork/AbCdEf",
        "title": "Test &amp; Title",
        "smaller_square_cover_url": "https://cdn.example/cover.jpg",
        "user": {"username": "artist", "full_name": "Artist Name", "medium_avatar_url": "https://cdn.example/a.jpg"},
        "is_adult_content": False,
    }
    base = parse_search_item(raw_search)
    check(base.title == "Test & Title", "标题 HTML 实体未解码")
    check(base.author_name == "Artist Name" and base.likes_count is None, "搜索条目解析错误")

    raw_detail = {
        "id": 100,
        "hash_id": "AbCdEf",
        "title": "Test &amp; Title",
        "permalink": "https://www.artstation.com/artwork/AbCdEf",
        "likes_count": 1234,
        "views_count": 5678,
        "published_at": "2026-02-10T07:24:22.584-06:00",
        "description": "<p>Hello</p><script>alert(1)</script><p><img src='x'></p>",
        "tags": ["Fantasy", "3D"],
        "software_items": [{"name": "ZBrush"}, {"name": "Maya"}, {"name": "ZBrush"}],
        "assets": [
            {"asset_type": "video", "image_url": "https://cdn.example/v.jpg", "has_image": True, "position": 2},
            {"asset_type": "image", "image_url": "https://cdn.example/2.jpg", "has_image": True, "position": 1, "width": 100, "height": 50},
            {"asset_type": "image", "image_url": "", "has_image": False, "position": 3},
            {"asset_type": "image", "image_url": "https://cdn.example/0.jpg", "has_image": True, "position": 0, "width": 1920, "height": 1080},
            {"asset_type": "marmoset", "image_url": "https://cdn.example/m.jpg", "has_image": True, "position": 4},
        ],
        "user": {"username": "artist", "full_name": "Artist Name"},
    }
    p = parse_project_detail(raw_detail, base)
    check(p.likes_count == 1234 and p.views_count == 5678, "点赞/浏览解析错误")
    check(p.published_year == 2026 and p.published_date == "2026-02-10", "发布时间解析错误")
    check(p.software == ["ZBrush", "Maya"], f"软件去重/解析错误：{p.software}")
    check(p.tags == ["Fantasy", "3D"], "标签解析错误")
    check([a["url"] for a in p.assets] == ["https://cdn.example/0.jpg", "https://cdn.example/2.jpg"], f"图片资源过滤/排序错误：{p.assets}")
    check(p.original_url == "https://www.artstation.com/artwork/AbCdEf", "原始链接错误")
    check(p.cover_url == "https://cdn.example/cover.jpg", "封面应保留搜索条目的封面")

    # 无法获取的字段保持为空/None，由界面显示“未知”
    raw_min = {"id": 101, "hash_id": "XyZ", "title": "Min", "description": "", "tags": [], "software_items": [], "assets": []}
    p2 = parse_project_detail(raw_min)
    check(p2.likes_count is None and p2.views_count is None and p2.published_at is None, "缺失字段应为 None")
    check(p2.software == [] and p2.tags == [] and p2.assets == [], "缺失列表应为空")
    check(p2.author_name == "未知" and p2.title == "Min", "作者缺失时应为未知")

    # 序列化往返
    d = p.to_dict()
    p3 = Project.from_dict(d)
    check(p3.likes_count == 1234 and p3.assets == p.assets and p3.description_html == p.description_html, "to_dict/from_dict 往返失败")


# ------------------------------------------------------------------ HTML 清理
def test_sanitize() -> None:
    raw = (
        '<div><p>Hello <strong>world</strong></p>'
        '<script>alert("x")</script><style>p{color:red}</style>'
        '<iframe src="https://evil"></iframe>'
        '<a href="https://example.com/a">link</a>'
        '<a href="javascript:alert(1)">bad</a>'
        '<img src="https://cdn.example/x.jpg">'
        '<p>Line<br>Break</p></div>'
    )
    cleaned = sanitize_description_html(raw)
    for bad in ("<script", "alert(\"x\")", "color:red", "<iframe", "javascript:", "<img"):
        check(bad not in cleaned, f"清理后仍包含 {bad!r}: {cleaned}")
    check('<a href="https://example.com/a">link</a>' in cleaned, "合法链接被误删")
    check("<strong>world</strong>" in cleaned and "<br>" in cleaned, "合法标签被误删")
    check(sanitize_description_html("") == "", "空介绍应返回空字符串")
    check(sanitize_description_html("<p><br></p>") == "", "仅空白的介绍应返回空字符串")
    check(sanitize_description_html("<img src='x'>") == "", "仅图片的介绍应返回空字符串")


# ------------------------------------------------------------------ 缓存
def test_cache() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="as_cache_"))
    try:
        cache = Cache(tmp / "c.sqlite3")
        check(cache.get_project(1) is None, "空缓存不应命中")
        p = Project(id=1, hash_id="h1", title="T", likes_count=10, detail_loaded=True)
        cache.save_project(p)
        got = cache.get_project(1)
        check(got is not None and got.likes_count == 10 and got.fetched_at > 0, "作品缓存读写失败")
        check(cache.get_project(1, max_age=-1) is None, "过期缓存不应命中")
        stale = Project(id=2, hash_id="h2", title="NoDetail", detail_loaded=False)
        cache.save_project(stale)
        check(cache.get_project(2) is None, "未加载详情的缓存不应命中")
        cache.save_search_page("2026", 1, 24, 999, [{"id": 1}])
        page = cache.get_search_page("2026", 1, 24)
        check(page is not None and page["total_count"] == 999 and page["items"] == [{"id": 1}], "搜索页缓存读写失败")
        cache.clear_search_pages("2025")
        check(cache.get_search_page("2026", 1, 24) is not None, "清除其他年份缓存影响了当前年份")
        cache.clear_search_pages("2026")
        check(cache.get_search_page("2026", 1, 24) is None, "清除搜索页缓存失败")
        check(cache.stats()["projects"] == 2, f"缓存统计错误：{cache.stats()}")
        cache.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ 页面就绪判定
class _FakeLocator:
    def __init__(self, body: str) -> None:
        self._body = body

    def inner_text(self, timeout: int = 0) -> str:
        return self._body


class _FakePage:
    def __init__(self, url: str, title: str, body: str) -> None:
        self.url = url
        self._title = title
        self._body = body

    def title(self) -> str:
        return self._title

    def locator(self, selector: str) -> _FakeLocator:
        return _FakeLocator(self._body)


def test_page_ready_challenge() -> None:
    w = BrowserWorker()
    # 标题里带 ArtStation 但正文是 Cloudflare 新版验证页：不能判定为已就绪
    w._page = _FakePage(
        "https://www.artstation.com/?sort_by=community&dimension=all",
        "ArtStation",
        "One more step\nPlease complete a security check to continue\nSession ID: 0123abcd IP Address: 1.2.3.4",
    )
    check(w._page_ready() is False, "Cloudflare “One more step” 验证页被误判为已就绪")
    check(w._page_shows_challenge() is True, "未识别出 Cloudflare “One more step” 验证页")

    # 正常首页
    w._page = _FakePage(
        "https://www.artstation.com/",
        "ArtStation - All Channels",
        "Explore Learn Shop Find a Job Hire Sign up Sign In Join the leading showcase platform for art and design.",
    )
    check(w._page_ready() is True, "正常 ArtStation 首页应判定为已就绪")
    check(w._page_shows_challenge() is False, "正常首页被误判为验证页")

    # 非 ArtStation 页面
    w._page = _FakePage("https://example.com/", "Example", "ArtStation")
    check(w._page_ready() is False, "非 ArtStation 域名的页面不应判定为已就绪")
    w._page = None
    check(w._page_ready() is False, "页面为空时不应判定为已就绪")

    # 网络错误不能被误判为“Edge 窗口被关闭”
    check(
        BrowserWorker._is_closed_error(
            Exception("Page.goto: net::ERR_CONNECTION_CLOSED at https://www.artstation.com/users/sign_in")
        )
        is False,
        "net::ERR_CONNECTION_CLOSED 被误判为 Edge 窗口被关闭",
    )
    check(
        BrowserWorker._is_closed_error(Exception("Page.goto: Target page, context or browser has been closed")) is True,
        "真正的窗口关闭错误未被识别",
    )
    check(BrowserWorker._is_closed_error(Exception("Target closed")) is True, "Target closed 未被识别")

    # 未就绪原因：验证页 vs 网络错误
    w = BrowserWorker()
    w._page = _FakePage(
        "https://www.artstation.com/",
        "Just a moment...",
        "One more step. Please complete a security check to continue",
    )
    kind, _msg = w._not_ready_info()
    check(kind == "challenge", f"验证页应返回 challenge，实际 {kind}")
    w._page = _FakePage("about:blank", "", "")
    w._last_nav_error = "Page.goto: net::ERR_CONNECTION_CLOSED at https://www.artstation.com/"
    kind, msg = w._not_ready_info()
    check(kind == "network" and "ERR_CONNECTION_CLOSED" in msg, f"网络错误应返回 network 并带原因，实际 {kind} / {msg}")


for fn in (test_parse_response, test_user_status, test_years, test_detail_parsing, test_sanitize, test_cache, test_page_ready_challenge):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        failures.append(f"{fn.__name__} 异常：{exc}")

if failures:
    print("FAILED:")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("UNIT_TESTS_OK")
