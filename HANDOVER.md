# 接手文档（HANDOVER）

> 项目：ArtStation 热门作品浏览工具 V0.1.0
> 更新日期：2026-12-23
> 对应代码：GitHub `main` 分支提交 `2b2ad4a`（2026-12-23 推送）
> 当前运行目录：`E:\WorkBuddyData\artstation-popular-browser`（由发布包解压，无 `.git`、无 `data\`）
> 源码仓库：https://github.com/Ice-Ein/artstation-popular-browser （作者 Ice-Ein，MIT License）
> 本地 Git 仓库（旧目录，保留完整历史）：`E:\WorkBuddyData\2026-12-23-08-51-23`

---

## 1. 一句话概览

一个 Windows 桌面小工具：用 **Microsoft Edge（Playwright 持久化上下文）+ PySide6** 抓取 ArtStation 公开作品，按 ArtStation 原生点赞数从高到低展示，支持按年份筛选、分页加载更多、查看作品完整介绍与全部公开图片，并在工具独立 Edge 配置目录中保存登录会话。

- 技术栈：Python 3.10+（实测 3.13）、Playwright 1.66（`channel="msedge"`，失败回退 `chrome`）、PySide6 6.12、requests、SQLite、Pillow
- 平台：仅 Windows（依赖本机 Edge 与 Qt）
- 排序：**服务端原生 `sorting=likes`**，不是本地二次排序
- 数据来源：ArtStation 前端自用的非官方接口（2026-12 调查验证，未来可能变化）

---

## 2. 当前状态速览

| 项目 | 状态 |
| --- | --- |
| 核心功能 | 已完成：年度/全部年份、原生点赞降序、持续分页（最多约 9,984 件）、详情页（介绍/软件/标签/全部公开图片）、图片查看器、**后台隐藏运行（默认不弹 Edge 窗口）**、**软件内账号登录（邮箱/密码表单）**、Edge 登录会话复用、游客模式、登录失效提示、403/429/人机验证暂停提示 |
| 自动化测试 | 8 个脚本全部通过（`UNIT_TESTS_OK` / `HIDDEN_LOGIN_OK` / `CLEAN_LOGIN_OK` / `LOGIN_FLOW_OK` / `BROWSER_RECOVERY_OK` / `UI_SMOKE_OK` / `YEAR_SWITCH_OK` / `test_worker_e2e`） |
| 登录 | **推荐“普通 Edge 窗口登录”**：关闭后台自动化 Edge → 用同一配置目录启动不带自动化/调试参数的普通 Edge 窗口由用户登录（风控概率最低）→ 关闭窗口或点“登录完成，检测并接管”→ 工具重启后台隐藏 Edge 并检测会话。**备用“软件内提交账号”**：自动填表，但自动化浏览器易被 Talon 风控拒绝（`Sign in failed` / `forbidden_authentication_method`）。人机验证（One more step / hCaptcha）必须真人完成（接口无 captcha_token 返回 400 `invalid_captcha`），工具不绕过 |
| 后台运行 | Edge 以正常有头模式启动但窗口创建在屏幕外（`--window-position=-32000,-32000`）并 `SW_HIDE` 隐藏（不占任务栏）；仅在 Cloudflare 验证/登录验证码/手动登录页时自动恢复窗口置前。环境变量 `ARTSTATION_SHOW_BROWSER=1` 可强制显示窗口 |
| 卸载 | `uninstall.bat`（`--yes` 仅清 `data\` 与 `__pycache__`；`--deps` 卸载 Python 包；`--all` 自删除整个程序目录） |
| 发布包 | 排除 `data/`、`.git`、`.workbuddy-ai`、`__pycache__` 后打包（新增 `app/window_control.py`、`tests/test_hidden_login.py`、`docs/后台运行与内置登录调研.md`） |
| 最新改动 | 后台隐藏运行 + 普通 Edge 窗口登录（推荐）/ 软件内自动填表登录（备用）+ 禁用后台翻译气泡（见 `docs/后台运行与内置登录调研.md`；已提交并推送 GitHub `main`：`2b2ad4a`） |

---

## 3. 目录结构（代码地图）

```
artstation-popular-browser/
├─ main.py                  # 入口：日志、QApplication、图标、MainWindow
├─ start.bat                # 启动（纯 ASCII 输出，自动探测 Python）
├─ install.bat              # 安装依赖（playwright / PySide6 / requests）
├─ uninstall.bat            # 卸载：清 data\、__pycache__，可选卸依赖/删目录
├─ requirements.txt
├─ README.md                # 面向用户的说明（功能、接口、限制、测试）
├─ HANDOVER.md              # 本文件（面向接手开发者）
├─ LICENSE                  # MIT
├─ app/
│  ├─ config.py             # 路径/URL/限速/TTL/分页上限等常量（55 行）
│  ├─ models.py             # 数据解析：作品、作者、点赞/浏览/时间、用户状态等（331 行）
│  ├─ cache.py              # SQLite 缓存：搜索页、详情（149 行）
│  ├─ image_loader.py       # 图片异步加载与磁盘缓存（130 行）
│  ├─ browser_worker.py     # 核心：Edge 生命周期、后台隐藏/恢复、软件内登录、接口请求、分页、详情、图库捕获
│  ├─ window_control.py     # Windows 窗口控制：识别屏幕外 Edge 窗口、SW_HIDE 隐藏、恢复到屏幕中央置前、居中坐标、查找浏览器 exe
│  └─ ui/
│     ├─ main_window.py     # 主窗口：工具栏、网格/详情切换、分页、登录对话框调度（752 行）
│     ├─ widgets.py         # FlowGrid 瀑布流卡片、Spinner、Dot 等（731 行）
│     ├─ detail_view.py     # 详情页：介绍、软件/标签、图片画廊、打开原页面（493 行）
│     ├─ dialogs.py         # LoginDialog、AccessNoticeDialog、ImageViewer（429 行）
│     └─ theme.py           # 深色主题 QSS（462 行）
├─ docs/screenshots/        # 测试自动生成的界面截图（01–15）
├─ docs/后台运行与内置登录调研.md  # headless/纯请求/窗口隐藏/登录接口的实测结论与实现说明
├─ tests/                   # 8 个测试脚本（见第 7 节）
└─ data/                    # 运行时生成（git 忽略）：cache、msedge_profile、logs、settings.json
```

运行时 `data/` 说明：

| 路径 | 内容 | 删除影响 |
| --- | --- | --- |
| `data/cache/artstation_cache.sqlite3` | 搜索页（TTL 6h）与详情（TTL 24h）缓存 | 重新请求接口 |
| `data/cache/images/` | 封面/详情图片磁盘缓存（URL SHA-1 命名 `.img`） | 重新下载图片 |
| `data/msedge_profile/` | 工具专用 Edge 配置，**含登录会话** | 需重新登录 |
| `data/chrome_profile/` | 仅当 Edge 启动失败回退 Chrome 时生成 | 一般可忽略 |
| `data/logs/app.log` | 轮转日志（1.5MB × 4） | 无影响 |
| `data/settings.json` | 仅存 `last_login` 摘要（id/username/显示名，不含凭证） | 丢失“上次登录”提示 |

---

## 4. 运行、安装、卸载、打包

### 4.1 运行

```bat
install.bat   :: 首次或缺少依赖时运行（pip install -r requirements.txt）
start.bat     :: 启动程序
```

或直接 `python main.py`（在项目根目录）。

### 4.2 卸载

```bat
uninstall.bat            :: 交互式确认
uninstall.bat --yes      :: 自动确认：只清 data\ 和 __pycache__，保留依赖与源码
uninstall.bat --yes --deps  :: 额外 pip uninstall playwright PySide6 ... requests
uninstall.bat --all      :: 清理后自删除整个程序目录
```

注意：`uninstall.bat` 会先结束命令行包含 `msedge_profile` 的 Edge 进程（只影响工具专用配置，不动日常 Edge），然后删 `data\`。**程序正在运行时不要执行**，否则会中断正在使用的 Edge 窗口。

### 4.3 重新打包（换目录/发布用）

发布包 = Git 跟踪文件（不含 `data/`、`.git/`、`.workbuddy-ai/`、`__pycache__/`），解压后顶层目录为 `artstation-popular-browser/`：

```bash
# 在 Git 仓库根目录执行（Python 标准库即可）
python - <<'PY'
import subprocess, zipfile
from pathlib import Path
root = Path.cwd()
out = root.parent / "artstation-popular-browser-v0.1.zip"
files = subprocess.check_output(["git", "ls-files"]).decode().splitlines()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in files:
        z.write(root / f, "artstation-popular-browser/" + f)
print(out)
PY
```

---

## 5. 核心架构与数据流

### 5.1 线程与任务模型

- **UI 主线程**：PySide6 窗口（`MainWindow`），只做展示与交互。
- **BrowserWorker（QThread）**：所有浏览器/网络操作都在这个线程里串行执行，通过 Qt Signal 回到主线程：
  - 队列：`_high`（高优先级：登录、详情、图库等）、`_low`（分页加载），`submit()` 入高优队列，`submit_load()` 带 `load_id` 用于丢弃过期分页。
  - 信号：`browser_ready`、`browser_failed`、`login_changed`、`login_expired`、`login_action`、`page_progress`、`page_item`、`page_loaded`、`page_failed`、`detail_ready`、`detail_failed`、`image_downloaded`、`gallery_progress`、`gallery_ready`、`notice`、`status`。
  - 任务类型（`_dispatch`）：`load_page`、`check_login`、`open_login`、`reload_login`、`logout`、`retry_ready`、`load_detail`、`download_gallery`、`shutdown`。

### 5.2 浏览器启动（`_launch_browser`）

```python
args = ["--window-size=1380,920", "--disable-background-mode"]
if self.hidden_window:               # 默认 True（HIDE_BROWSER_WINDOW）
    args.append("--window-position=-32000,-32000")   # 窗口先创建在屏幕外
pw.chromium.launch_persistent_context(
    user_data_dir=str(profile),      # data/{channel}_profile（测试可用 profile_root 指向临时目录）
    channel=channel,                 # 默认 msedge，失败回退 chrome
    headless=False,                  # 不能用 headless：Cloudflare 会 403 人机验证（见第 6 节）
    viewport={"width": 1440, "height": 900},
    locale="en-US",
    chromium_sandbox=True,           # 不传 --no-sandbox
    args=args,
)
```

- 通道可用环境变量 `ARTSTATION_BROWSER` 覆盖；`ARTSTATION_SHOW_BROWSER=1` 可强制显示 Edge 窗口（关闭后台隐藏，调试用）。
- **后台隐藏运行**：启动后用 `window_control.wait_for_offscreen_window()` 找到屏幕外的工具专用 Edge 顶层窗口，`ShowWindow(hwnd, SW_HIDE)` 隐藏（不占任务栏）。`_reveal_browser_window()` 在需要人工操作时把它恢复/居中/置前；`_hide_browser_window()` 在登录成功、退出登录后重新隐藏。只操作带 `--window-position=-32000,-32000` 的自有窗口，不触碰日常 Edge。
- 页面关闭/Edge 进程被关掉时，`_ensure_ready` / 各任务会调用 `_restart_browser()`，用**同一配置目录**重启并重新隐藏，登录会话保留。

### 5.3 接口清单（`_fetch_raw` 在页面内用 `fetch(credentials:'include')` 发同源请求）

| 用途 | 方法与路径 | 要点 |
| --- | --- | --- |
| 首页就绪 | `GET https://www.artstation.com/` | 校验标题/正文含 artstation 且不是验证页 |
| 登录状态 | `GET /api/v2/auth/user_data.json` | 以是否返回 `id` 判断登录；`parse_user_status` 解析 |
| 公开 CSRF 令牌 | `POST /api/v2/csrf_protection/token.json` | body `{"create_csrf_token_request":"true"}`，令牌放请求头 `public-csrf-token`，412 时刷新重试 |
| 搜索作品 | `POST /api/v2/search/projects.json` | `sorting=likes`、`pro_first=0`、空关键词 + `published_at` 的 `date_range`（按年时前后各留 1 天缓冲）、`page`、`per_page=24`；`page×per_page ≤ 10000` |
| 作品详情 | `GET /projects/{hash_id}.json` | 取完整介绍、软件、标签、assets 列表、作者等 |
| 图库图片 | 同源隐藏 iframe `#__as_gallery_frame` 加载作品页 | `page.on("response")` 捕获图片响应，再在 iframe 内滚动触发懒加载（约 14 秒窗口），完成后移除 iframe |

响应解析统一走 `_parse_response(res, what)`，映射成 `ApiError(kind, message, status)`。

### 5.4 排序、过滤与分页

- 排名完全来自 ArtStation 搜索接口：`sorting=likes`、`pro_first=0`，界面不重新排序。
- 年份过滤：请求时前后各留 1 天，取详情后按 `published_at` 本地时区年份精确筛选；同时过滤成人内容（`is_adult_content` / `hide_as_adult`）。被过滤数量显示在底部摘要。
- 分页：每页 24 件，第 N 页需逐件取详情（`DETAIL_MIN_INTERVAL=0.45s`，搜索间隔 `SEARCH_MIN_INTERVAL=2.0s`），所以首次加载一页约 10–13 秒。
- 接口硬上限 `page × per_page ≤ 10000` → 最多约 9,984 件（第 416 页），到达后禁用“加载更多”并提示 `api_limit`。

### 5.5 登录流程（重要）

**A. 普通 Edge 窗口登录（推荐，`browser_login` 任务，`_job_browser_login`）**

背景：软件内自动填表（原方案）走 Playwright 驱动的 Edge，带自动化特征（`navigator.webdriver=true`、CDP 会话），Epic Talon 易判定为自动化登录——用户实测“做完验证后页面报错”（典型为 `Sign in failed` / `forbidden_authentication_method` / 反复弹验证）。因此主流程改为普通窗口登录。

1. 点顶部登录状态打开对话框，点 **“普通 Edge 窗口登录（推荐）”** → `worker.submit("browser_login")`。
2. Worker：`_shutdown_context_for_clean_login()` 关闭 Playwright 上下文并释放配置目录锁 → `window_control.find_browser_executable()` 找 `msedge.exe`（备用 `chrome.exe`）→ `subprocess.Popen` 启动普通 Edge：
   `exe --user-data-dir=<profile> --no-first-run --no-default-browser-check --disable-background-mode --window-size=1380,920 --window-position=<居中坐标> LOGIN_URL`
   **不能带** `--remote-debugging-port` / Playwright 自动化参数；**必须显式给屏幕内 `--window-position`**（配置目录里存有后台窗口的 -32000 坐标，不指定会继承到屏幕外导致看不到窗口）。
3. 发 `login_prompt{stage:"clean_window"}`，对话框显示“登录完成，检测并接管”按钮（`finish_btn`）并停止转圈。用户在弹出的普通 Edge 窗口里正常输入账号密码、完成人机验证/两步验证。
4. 结束等待的两种方式：用户关闭普通 Edge 窗口（`proc.poll() is not None`），或点击“登录完成，检测并接管”（界面线程调用 `worker.request_finish_clean_login()` 设置 `_clean_login_finish` 事件）。
5. Worker `_terminate_clean_login()`：`taskkill /PID <pid>` 优雅关闭，超时再 `/T /F`，等待 0.8s 释放配置目录锁 → `_restart_browser("普通窗口登录结束，重新接管")` 用同一配置目录重启后台隐藏 Playwright Edge → `_ensure_ready()` → `_check_login_internal()` 检查 `user_data.json`。
6. 已登录：发 `browser_login{ok:True,status}`，界面显示“已登录 · 用户名”；未登录：发 `browser_login{ok:False}`“未检测到登录状态…”，不谎报成功；超时（默认 `max(login_timeout*4, 600)` 秒）提示重新点击。
7. 应用退出时 `_cleanup()` 会先 `_terminate_clean_login()` 关闭普通登录窗口，避免配置目录被占用导致下次启动失败。

**B. 软件内账号登录（备用，`password_login` 任务）**

1. 对话框“方式二（备用）”输入 ArtStation **邮箱 + 密码**，点“软件内登录”（回车同效）。对话框先做非空/邮箱格式校验，再发 `password_login_requested(email, password)` → `worker.submit("password_login", email=..., password=...)`。
2. Worker（`_job_password_login`）：确保浏览器可用并 `_ensure_ready()` → 在后台登录标签页 `_open_login_page_once(reload=True, reveal=False)` 打开 `/users/sign_in`（重定向到首页 `#signin` 弹窗，**不弹窗口**）→ `page.fill("#user_email" / "#user_password")` → `page.click(".btn-signin")`。等价于真人在表单点 Sign in，走 ArtStation 自己前端逻辑。
3. 轮询（每 1.5s，默认 `login_timeout=240s`，测试可传短超时）：
   - `#talon_container_artstation_prod` 可见 / 页面含 “one more step” → 发 `login_prompt{stage:"challenge"}`，`_reveal_browser_window()` 把 Edge 窗口恢复到屏幕中央并置前，提示用户手动完成 hCaptcha；
   - URL 含 `/2fa` 或 `/otp` → 发 `login_prompt{stage:"2fa"/"otp"}` 并弹窗，提示输入动态码/邮箱验证码；
   - 页面出现 `Invalid email or password` / `Too many requests` 等 → 发 `password_login{ok:False}` + 中文原因；
   - `GET /api/v2/auth/user_data.json` 返回有 `id` → 关闭登录标签页 → `_check_login_internal()` 发 `login_changed`、写 `settings.json` → `_hide_browser_window()` → 发 `password_login{ok:True,status,message}`；
   - 超时 → `password_login{ok:False}`“登录未完成：等待超时…”。
4. **安全**：密码只写入工具专用 Edge 的登录页表单，不写入日志/设置/磁盘，提交后局部变量清空；对话框在成功/失败后清空密码框。

**为什么验证码无法在软件内原生完成（实测 2026-12-23）**：登录接口 `POST /api/v2/authentication/session/login.json` 不带 Talon(hCaptcha) 令牌时直接返回 `400 {"message":"Captcha is not valid","code":"invalid_captcha"}`；前端提交前必须 `talonClient.execute()` 由真人完成 hCaptcha，才拿到 `captcha_token/captcha_session_id/captcha_public_ip`。工具不自动求解/不绕过，所以保留“验证码在自动弹出的 Edge 窗口中由真人完成”。详见 `docs/后台运行与内置登录调研.md`。

**C. 旧手动登录任务（`open_login` / `reload_login`，保留供测试与兼容，对话框已不再提供按钮）**

说明：这两个任务由 Playwright 驱动的 Edge 打开登录页，同样带自动化特征，真实登录已改用 A 的普通窗口方式；`tests/test_login_flow.py`、`tests/test_browser_recovery.py` 仍在使用它们做流程/恢复验证。

1. `open_login` → Worker 在现有后台 Edge 上下文中新开标签页打开 `https://www.artstation.com/users/sign_in`，并 `_reveal_browser_window()`（后台隐藏模式会把窗口恢复显示）。
2. 用户在 Edge 窗口里手动输入账号密码，点 **Sign in**，按页面提示完成 hCaptcha。
3. `reload_login`（`reload=True`）重新导航登录页并恢复窗口，失败时不会关闭登录页。
4. 对话框 **“检测登录状态”**（`check_login` → `user_data.json` 有 `id` 即成功；登录成功会自动重新隐藏窗口）。顶部状态变为“已登录 · 用户名”，`settings.json` 记录 `last_login` 摘要。
5. 会话由 Edge 保存在 `data/msedge_profile`，下次启动自动复用。启动时若 `last_login` 存在但 `user_data.json` 无 `id`，发 `login_expired` 提示重新登录。
6. **退出登录**：`context.clear_cookies()` + 清 `last_login` + 重新隐藏窗口，只影响工具专用配置，不影响日常 Edge。

**为什么不能复用日常 Edge 的登录状态（已实测，不要重复踩坑）**：
- Edge 159 拒绝在默认配置目录开启远程调试：`DevTools remote debugging requires a non-default data directory. Specify this using --user-data-dir.`（`launch_persistent_context(channel="msedge", user_data_dir=<系统 User Data>)` 与直接 `msedge.exe --remote-debugging-port` 均失败）。
- Edge Cookie 为 `v20` app-bound 加密（`Local State` 含 `app_bound_encrypted_key`），复制 `Local State + Network/Cookies + Preferences + Local Storage` 到其他目录后 Cookie 基本全部失效（实测 3367 → 26 条，ArtStation 登录态丢失）。

### 5.6 验证页识别与网络错误处理

- 挑战页关键字（`CHALLENGE_MARKERS`）：`one more step`、`complete a security check`、`security check to continue`、`cf-turnstile`，以及原有 Cloudflare / hCaptcha 常见词；`_looks_like_challenge` 对标题和正文都判断。
- `_page_ready()`：标题或正文像验证页 → 未就绪；否则需含 `artstation`。
- `_goto_home()`：已就绪直接返回；否则 `_navigate` 重新加载（让空白验证挂件重新渲染），最多等 35 秒；检测到验证页时 `bring_to_front()` 一次。
- `_not_ready_info()`：区分 `challenge`（提示在 Edge 窗口完成验证后点“重试”）与 `network`（带 `_last_nav_error` 详情，提示检查网络）。
- `_is_closed_error()`：**先排除 `net::err_`**（`net::ERR_CONNECTION_CLOSED` 等是网络错误，不是窗口关闭），再匹配 `has been closed` / `target closed` / `browser has disconnected` / `browser has been closed`。
- `_navigate(page, url, attempts=3)`：网络类异常自动重试 3 次、间隔 1.5 秒；窗口关闭类异常直接抛出。

### 5.7 错误类型与界面表现

| kind | 触发 | 界面处理 |
| --- | --- | --- |
| `challenge` | 页面是验证页 / 403 响应体像验证页 | 弹 `AccessNoticeDialog`“需要完成人机验证”，暂停加载；Edge 置前；不绕过 |
| `rate_limit` | HTTP 429 | 暂停，提示等待几分钟后重试，不自动重试 |
| `forbidden` | HTTP 403 非验证 | 暂停提示稍后重试 |
| `auth` | HTTP 401 | 提示重新登录 |
| `api_limit` | 分页上限（code `page` 或含 `product of page`） | 提示已到接口上限，禁用加载更多 |
| `not_found` | 404 | 单件详情失败时跳过并计数 |
| `api` | 其他 4xx/5xx / 非 JSON | 提示接口异常/服务不可用 |
| `csrf` | HTTP 412 | 刷新公开令牌后重试，仍失败则提示重试 |
| `browser` | 页面/上下文异常、请求失败 | 提示浏览器异常，必要时自动重启 Edge |
| `network` | 无法连接 ArtStation（`_last_nav_error`） | 暂停，提示检查网络后点“重试”；不误判为窗口关闭 |

---

## 6. 关键设计决策与踩坑记录（必读）

1. **`--no-sandbox` 黄色警告条**：Playwright 默认给 Chromium/Edge 传 `--no-sandbox`。改用 `chromium_sandbox=True` 后，`edge://version` 命令行不再含该参数，警告条消失。不要为了“启动更稳”改回 `args=["--no-sandbox"]`。
2. **后台驻留锁配置目录**：加 `--disable-background-mode`，工具退出后 Edge 不驻留后台，`data/msedge_profile/lockfile` 能及时释放。
3. **Edge 窗口被关闭自动恢复**：用户关掉工具打开的 Edge 后，下次加载/刷新/打开登录页会自动用同一配置目录重启 Edge（`_restart_browser`），登录会话保留；`tests/test_browser_recovery.py` 覆盖。
4. **`net::ERR_CONNECTION_CLOSED` 误判**：旧代码把 `"connection closed"` 当作窗口关闭，导致打开登录页时误重启 Edge。现已在 `_is_closed_error` 排除 `net::err_`，并新增 `_navigate` 重试与 `network` 提示。
5. **新版验证页标题含 “ArtStation”**：Cloudflare 新版 “One more step” 页面标题/正文可能带 ArtStation，旧 `_page_ready` 只看标题会误判就绪；现在标题与正文都做挑战检测。
6. **空白验证挂件**：验证页不重新加载时挂件可能一直空白。`_goto_home` 未就绪时总是重新导航；`reload_login` 任务可重新导航登录页（对话框已改用普通 Edge 窗口登录，不再提供“重新加载登录页”按钮；普通 Edge 窗口中刷新页面即可）。
7. **登录人机验证是 Epic Talon + hCaptcha**：2026-12 实测，登录弹窗 Sign in 触发 `talon-service-prod.ecosec.on.epicgames.com/v1/init/execute`（`plan.mode = h_captcha`，sitekey `ef5de077-...`），随后 `api.hcaptcha.com/getcaptcha` 下发图片/动态题，页面是 “One more step” 遮罩。**这是真人验证，不能也不应自动化绕过**；在 Playwright 启动的 Edge 中可正常渲染，用户手动完成即可。
8. **测试不要与正在运行的程序并发**：UI/登录/恢复测试都会用 `data/msedge_profile` 启动 Edge，和正在运行的程序冲突（会回退 Chrome 或报 `Target page, context or browser has been closed`）。跑测试前先关闭程序（或至少不要同时跑 UI 类测试）。
9. **`uninstall.bat` 会结束工具专用 Edge 进程**：程序运行中执行会中断它的 Edge 窗口（程序会自动重启 Edge，但缓存/日志会被清）。用户正常使用时不要代跑卸载。
10. **不能用 `headless=True` 实现“无窗口”**：实测 headless 下 UA 含 `HeadlessChrome`，Cloudflare 直接 403 “One more step”，首页/作品页/`/projects/{hash}.json` 全被拦，35 秒也不会自动通过。伪造指纹/UA 属绕过访问限制，不做。正确做法是“有头 + 窗口隐藏”（第 5.2 节）。
11. **纯 `requests` 也不够**：搜索/CSRF/user_data 公开接口可直连 200，但首页 HTML、`/artwork/{hash}`、`/projects/{hash}.json` 都是 403，详情与图库仍依赖通过 Cloudflare 的真实浏览器会话。
12. **`SW_HIDE` 隐藏窗口不影响页面运行**：隐藏后 `document.visibilityState` 仍为 `visible`，Playwright 默认禁用后台节流，详情接口与图库 iframe 抓图均实测正常。
13. **窗口句柄识别方式**：只认“屏幕外坐标（left/top ≤ -30000）+ `Chrome_WidgetWin_1`”的顶层窗口（由启动参数 `--window-position=-32000,-32000` 保证唯一），不要改成按标题匹配（中英文标题不一致）。`_restart_browser` 必须重置 `_hwnd/_window_hidden`。
14. **隐藏模式下不要直接 `page.bring_to_front()` 当作“弹出窗口”**：它不会把 `SW_HIDE` 的窗口显示出来，统一走 `_reveal_browser_window()`；需要用户操作的地方（`_goto_home` 检测到挑战、`_open_login_page_once(reveal=True)`、登录 challenge/2fa/otp）都已接入。
15. **测试隔离**：`BrowserWorker(profile_root=tmp)` 可把 Edge 配置目录指向临时目录，`tests/test_hidden_login.py`、`tests/test_clean_login.py` 因此可以和正在运行的程序并存；其余旧测试仍用默认 `data/msedge_profile`，跑之前先关闭正在运行的程序。
16. **后台隐藏模式必须禁用 Edge 翻译/崩溃恢复气泡**：否则页面加载后 Edge 会在屏幕左上角弹出 344×206 的“翻译此页”顶层窗口（`IsWindowVisible=True`，`SW_HIDE` 主窗口管不到）。启动参数已加 `--disable-translate`、`--disable-features=Translate,TranslateUI,msEdgeTranslate,msEdgeDefine`、`--disable-session-crashed-bubble`、`--hide-crash-restore-bubble`，修改启动参数时不要删掉。
17. **自动化浏览器登录会被 Talon 风控拒绝**：`page.fill/click` 填表在 Playwright Edge（`navigator.webdriver=true`）中容易被判定为自动化登录，完成 hCaptcha 后仍可能 `Sign in failed` / 跳转 `/?authentication_error=forbidden_authentication_method`。所以登录主流程是普通 Edge 窗口（无自动化参数、无 CDP）；`_job_password_login` 里已增加 `authentication_error=`、`Sign in failed...`、`Too many requests, please try again later` 检测，并在提示里引导改用普通窗口登录。
18. **普通 Edge 登录窗口必须显式 `--window-position`**：同一配置目录保存着后台窗口的屏幕外坐标（-32000），不指定位置时普通窗口会继承到屏幕外（实测不可见）。用 `window_control.centered_window_position()` 给屏幕内居中坐标；测试断言普通窗口“可见 + 屏幕内 + 命令行无 `--remote-debugging-port`/`--enable-automation`”。
19. **同一配置目录不能被两个浏览器进程同时占用**：普通窗口登录前必须先 `_shutdown_context_for_clean_login()` 关闭 Playwright；接管前必须 `_terminate_clean_login()` 等进程退出并等待 ~0.8s 释放锁，再 `_restart_browser()`，否则 Playwright 启动会失败或回退 Chrome。
20. **“不能脱离浏览器”的实测依据**（回应“真的不能脱离 Edge 吗”）：搜索接口返回的作品项只有 `hash_id/hide_as_adult/icons/id/is_adult_content/smaller_square_cover_url/title/url/user`，没有介绍/软件/标签/assets；详情 JSON `/projects/{hash}.json` 与作品页 `/artwork/{hash}` 用 requests 一律 403，`/api/v2/projects/{id}.json` 为 404；headless 也是 403。可以不用 Microsoft Edge（`ARTSTATION_BROWSER=chrome` 或自动回退 Chrome/普通窗口登录优先 Edge 次选 Chrome），但去不掉真实浏览器进程。

---

## 7. 测试

全部在项目根目录运行（真实 Edge + 真实 ArtStation 数据，需联网）：

| 脚本 | 验证内容 | 大致耗时 |
| --- | --- | --- |
| `python tests/test_units.py` | 纯单元测试：解析、挑战识别、`_page_ready`、`_is_closed_error`、`_not_ready_info` 等（不启动浏览器） | <5s |
| `python tests/test_worker_e2e.py [--fast]` | 真实 Edge：首页就绪、登录状态、年度第 1/2 页点赞降序、缓存命中、详情图库捕获 | 1–2 分钟 |
| `python tests/test_login_flow.py` | 游客启动 → 打开登录页 → 重新加载登录页 → 检测登录 → 退出登录；登录失效提示流程（不涉及真实账号密码） | ~30s |
| `python tests/test_hidden_login.py` | 后台隐藏运行 + 软件内登录（备用方式）：启动后窗口隐藏、隐藏态加载作品、邮箱格式校验、占位错误账号提交后检测到人机验证并自动弹窗、超时失败、退出登录后重新隐藏（临时配置目录，不涉及真实账号；若 IP 被 Cloudflare 临时加严则自动记为环境拦截） | ~30–60s |
| `python tests/test_clean_login.py` | 普通 Edge 窗口登录（推荐方式）：后台自动化窗口关闭、普通 Edge 窗口可见在屏幕内且无自动化/调试参数、点“登录完成，检测并接管”和手动关闭窗口两条路径都自动接管并正确返回未登录、后台窗口重新隐藏、无残留进程（临时配置目录） | ~30s |
| `python tests/test_browser_recovery.py` | 结束 `msedge_profile` 进程模拟关闭 Edge 窗口 → 自动重启并恢复登录页/检测/加载 | ~40s |
| `python tests/test_year_switch.py` | 默认年度缓存 → 上一年度 → 全部年份 → 切回 → 刷新；截图输出 `docs/screenshots/` | 1–2 分钟 |
| `python tests/test_ui_smoke.py` | 真实 MainWindow：网格、详情、图片查看器、登录对话框、429 提示、加载更多；生成截图 `01`–`12` | ~1 分钟 |

最近一次结果：以上 8 个全部通过（`UI_SMOKE_OK`、`HIDDEN_LOGIN_OK`、`CLEAN_LOGIN_OK` 等）。注意 `test_ui_smoke.py` 的截图会覆盖 `docs/screenshots/`（`09_login_dialog.jpg` 已更新为新版账号登录对话框）。

---

## 8. 已知限制

- 仅 Windows 桌面。
- 后台隐藏运行 = 有头 Edge 进程 + 隐藏窗口，不是无头模式（headless 会被 Cloudflare 403，见第 6 节第 10 条）；任务管理器里仍能看到带 `data\msedge_profile` 的 `msedge.exe`。
- 不能复用日常 Edge 登录状态（原因见 5.5）；需在软件内登录一次。
- 登录人机验证（Talon/hCaptcha）与两步验证必须真人在 Edge 窗口完成，工具不会自动求解或绕过。推荐用“普通 Edge 窗口登录”（无自动化特征、风控概率最低）；“软件内提交账号”为备用，容易被 Talon 风控拒绝（提示中会建议改用普通窗口）。
- 登录成功后会话保存在 `data/msedge_profile`，不保存密码；每次重新登录需重新输入密码（普通窗口登录时输入在 Edge 窗口内，软件内登录时输入在对话框内）。
- 不能脱离浏览器进程：纯 HTTP 请求与 headless 均被 Cloudflare 403（见第 6 节第 20 条）；可以用 Chrome 代替 Microsoft Edge，但去不掉真实浏览器。
- 调研阶段短时间多次重启浏览器可能让 Cloudflare 临时提高挑战概率（曾出现一次详情接口 403 挑战，间隔数分钟后恢复），遇挑战工具只暂停提示，不绕过。
- 作品详情逐件获取，每页首次约 10–13 秒（限速所致）。
- 图库图片依赖作品页懒加载，图片极多或网络慢时可能个别缺失，界面会提示数量并提供“重试加载图片”。
- 搜索接口为 ArtStation 非官方接口，未来可能变化；分页上限约 9,984 件。
- 依赖本机安装 Microsoft Edge（Chrome 仅作备用回退）。

---

## 9. 后续可做（按优先级参考）

1. **登录完成自动检测**：登录标签页轮询 `user_data.json`，检测到登录自动关闭登录页并更新状态，省去手动点“检测登录状态”。
2. **登录页验证状态提示**：在对话框实时显示登录标签页是否出现 “One more step” 验证，提示用户去 Edge 窗口完成。
3. **打包成独立 exe**（PyInstaller/Nuitka）：注意 PySide6 + Playwright 体积较大，且仍需本机 Edge 或内置 Chromium。
4. **图片/详情加载优化**：详情并发仍受站点限速约束，可考虑只对可见卡片懒加载详情。
5. **可选“仅当前可见卡片加载”**，降低首屏等待。
6. **更多年份/日期范围筛选**（目前仅年份 + 全部年份）。
7. **更新 `docs/screenshots`**：UI 改动后运行 `test_ui_smoke.py` / `test_year_switch.py` 重生成。

---

## 10. 发布与版本管理

- 仓库：`https://github.com/Ice-Ein/artstation-popular-browser`，分支 `main`，MIT License。
- 提交历史：
  - `2b2a91d` Initial commit: ArtStation 热门作品浏览工具 V0.1
  - `480f8fc` Add uninstall.bat; auto-restart Edge when its window is closed
  - `1a75fdd` Drop --no-sandbox flag; detect new Cloudflare challenge page; clarify Edge profile limitation
  - `07ed8f2` Fix ERR_CONNECTION_CLOSED misclassified as closed browser; reload challenge page on retry; add network error prompts
  - `a548145` Clarify login human verification (hCaptcha) and add reload-login-page action
  - `2b2ad4a` Run Edge hidden in background; add in-app login and clean-window login
- 新目录 `E:\WorkBuddyData\artstation-popular-browser` 是发布包解压出来的**无 Git 副本**；要提交代码请回到旧目录 `E:\WorkBuddyData\2026-12-23-08-51-23`（有完整 `.git`，已同步到 `2b2ad4a`），或重新 `git clone`。
- 2026-12-23 新增并已推送 `2b2ad4a`：`app/window_control.py`、`tests/test_hidden_login.py`、`tests/test_clean_login.py`、`docs/后台运行与内置登录调研.md`、`HANDOVER.md`，以及 `config.py` / `browser_worker.py` / `ui/dialogs.py` / `ui/main_window.py` / `ui/theme.py` / `README.md` / `docs/screenshots/*.jpg` 的后台隐藏、普通 Edge 窗口登录与软件内登录改动。改动前源码备份在 `E:\WorkBuddyData\artstation-popular-browser-backup-20261223`。
- 推送：本机原先没有 `git`，已通过 `winget install Git.Git` 安装（`C:\Program Files\Git\cmd\git.exe`）；`git push` 时 Git Credential Manager 自动完成浏览器授权，凭据由 GCM 管理、不写入仓库或日志。新机器上可直接 `git clone` 后按提交历史继续。
- `.gitignore` 已忽略 `data/`、`__pycache__/`、`*.pyc`、`.workbuddy-ai/`、`_probe/` 等；提交前用 `git status` 确认没有把 `data/`、账号密码、截图缓存提交进去。

---

## 11. 维护红线

- **不要**把用户账号密码、Cookie、令牌写进任何仓库文件、README、日志或提交；测试登录用临时进程内环境变量，用完删除探针。
- **不要**实现验证码自动识别/绕过/打码；遇到验证码、403、429 只能暂停并提示用户，遵守 ArtStation 访问限制与 ToS。
- **不要**提高请求频率或并发轰炸接口；保持 `SEARCH_MIN_INTERVAL=2.0`、`DETAIL_MIN_INTERVAL=0.45` 及串行请求。
- **不要**让工具读写/复制系统默认 Edge 配置目录或 Cookie 数据库。
- 不要把 `data/` 打进发布包。
- 修改 `browser_worker.py` 后务必跑 `test_units.py` + `test_hidden_login.py` + `test_clean_login.py` + `test_login_flow.py` + `test_browser_recovery.py`（必要时加 UI 冒烟）。
- **不要**为了“降低风控”去掉普通登录窗口的普通进程特征或给 Playwright 浏览器加反检测脚本（隐藏 `navigator.webdriver` 等）；登录走普通 Edge 窗口即可。连续测试/重试会让当前 IP 被 Cloudflare 临时加严（表现为首页或详情接口 403 挑战），此时应停止请求、等待几分钟再试，不要高频重试。

---

## 12. 快速排障 FAQ

| 现象 | 排查/处理 |
| --- | --- |
| 启动提示“Edge 窗口不可用，正在重新启动浏览器…” | 正常自动恢复流程；等 3–5 秒。若持续失败，检查本机 Edge 是否可正常启动 |
| 登录做完验证后页面报错 / 反复弹验证 | 这是 Playwright 自动化浏览器被 Talon 风控拦截；关闭该 Edge 窗口，改用登录对话框“方式一：普通 Edge 窗口登录（推荐）”，在普通 Edge 窗口中登录。若刚连续重试过，等几分钟再试 |
| 登录页显示 “One more step” 且验证框空白 | 普通窗口方式下在 Edge 窗口里刷新页面；等待挂件渲染后手动完成 hCaptcha |
| 提示“无法连接 ArtStation（Page.goto: net::ERR_CONNECTION_CLOSED…）” | 网络/代理波动，检查网络后点“重试”；工具不会高频重试 |
| 提示“需要完成人机验证” | 在置前的 Edge 窗口完成验证，页面进入 ArtStation 后点“重试” |
| 提示“已达到接口分页上限” | 正常限制：`page×per_page ≤ 10000`，约 9,984 件 |
| 日志在哪 | `data/logs/app.log`（轮转 1.5MB × 4） |
| 想彻底重置 | 关闭程序 → 运行 `uninstall.bat --yes`（或手动删 `data\`）→ 重新 `start.bat` |
| 登录会话失效 | 启动/刷新时弹“登录状态已失效”，重新登录即可；游客模式仍可浏览公开作品 |
