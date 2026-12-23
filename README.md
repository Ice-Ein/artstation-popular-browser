# ArtStation 热门作品浏览工具 V0.1

一个在 Windows 本地运行的 ArtStation 公开作品浏览工具：用 **Microsoft Edge 真实浏览器会话** 访问 ArtStation，按 **网站原生点赞排序** 获取真实作品数据，在简洁的深色界面里浏览年度热门作品、查看完整介绍与全部公开图片。

> 技术栈：Python 3 + Playwright（驱动系统 Microsoft Edge）+ PySide6（Qt 桌面界面）+ SQLite 本地缓存。
> 本项目为个人学习/自用工具，与 ArtStation 官方无关，未使用任何模拟数据。

![作品网格](docs/screenshots/01_grid.jpg)

## 功能特性

- **原生点赞排序**：调用 ArtStation 搜索接口 `sorting=likes`，由服务端按点赞数从高到低返回；不是只对已采集数据做本地排序。
- **默认当前年度，可选其他年份或全部年份**：默认展示当前年度（2026）发布的作品，年份下拉框可选择任意年份（2000 至今）或“全部年份”。
- **不设 Top 30 上限**：每页 24 件，底部“加载更多”持续加载下一页，直到接口分页上限或没有更多数据。
- **真实数据字段**：封面、名称、作者、点赞数、浏览数、发布时间、作者完整作品介绍（原文 HTML 安全清理后展示）、使用软件、标签、全部公开图片、ArtStation 原始作品链接。无法获取的字段统一显示“未知”，不做编造。
- **详情页**：完整介绍、使用软件与标签、全部公开图片（点击任意图片可放大、滚轮缩放、拖动平移）、打开原页面按钮。
- **Edge 登录会话复用**：在由本工具管理的 Edge 窗口中手动登录 ArtStation，会话保存在本机应用专用 Edge 配置目录，下次启动自动复用；支持游客模式；登录失效时提示重新登录。
- **本地缓存**：搜索分页（6 小时）与作品详情（24 小时）缓存到 SQLite；封面与作品图片缓存到本地磁盘，避免重复请求。
- **访问限制保护**：遇到人机验证、HTTP 403、HTTP 429 等情况时暂停加载并弹窗提示，不自动重试、不绕过验证。
- **不依赖外部 CDN**：界面样式、图标、加载动画全部由 Qt 本地绘制。

| 作品详情（介绍 / 软件 / 标签） | 全部公开图片 |
| --- | --- |
| ![详情页](docs/screenshots/04_detail_desc.jpg) | ![图片画廊](docs/screenshots/05_detail_gallery.jpg) |

| 全部年份 | 加载更多 |
| --- | --- |
| ![全部年份](docs/screenshots/14_all_years.jpg) | ![底部加载更多](docs/screenshots/12_grid_bottom.jpg) |

| Edge 登录状态 | 访问限制提示 |
| --- | --- |
| ![登录对话框](docs/screenshots/09_login_dialog.jpg) | ![429 提示](docs/screenshots/10_rate_limit_notice.jpg) |

## 环境要求

- Windows 10 / 11（64 位）
- Python 3.10 及以上（开发与测试环境：Python 3.13）
- Microsoft Edge（Windows 自带；若 Edge 不可用会自动尝试本机 Chrome 作为备用通道）

## 安装与启动

```text
1. 双击 install.bat       # 安装 playwright / PySide6 / requests 并校验环境
2. 双击 start.bat         # 启动程序
```

也可以手动执行：

```bat
python -m pip install -r requirements.txt
python main.py
```

`install.bat` / `start.bat` 会依次尝试 `py -3`、`python`、`py` 寻找可用的 Python 3.10+ 解释器，输出为英文以避免不同系统代码页导致的乱码问题。

首次启动会：

1. 启动一个由本工具管理的 Microsoft Edge 窗口并打开 ArtStation 首页（出现 Cloudflare 人机验证时请在该 Edge 窗口中手动完成，本工具不会尝试绕过）；
2. 自动加载当前年度第 1 页（24 件作品，首次需要逐件获取详情，约 12 秒）；
3. 之后再次打开会直接使用本地缓存，几秒内即可显示。

> 启动后请保持该 Edge 窗口打开：本工具的所有接口请求与图片加载都通过这个真实浏览器会话完成。如果不小心关闭了该 Edge 窗口，下次加载、刷新或打开登录页时工具会自动重新启动 Edge（使用同一配置目录，登录会话保留）。

### 卸载

本工具是绿色程序：不写注册表、不装系统服务，所有运行数据都在项目目录的 `data\` 下。双击 `uninstall.bat` 即可卸载：

```text
1. 删除本地数据 data\（SQLite 缓存、图片缓存、应用专用 Edge 配置 data\msedge_profile（含登录会话）、日志、settings.json）
2. 询问是否同时卸载 Python 依赖（playwright / PySide6 / requests，默认否，避免影响其他项目）
3. 询问是否删除整个程序目录（源码、脚本、README、截图，默认否）
```

- 卸载只会结束使用 `data\msedge_profile` 的应用专用 Edge 进程，不会影响你日常使用的系统 Edge 及其登录状态。
- 支持命令行参数：`uninstall.bat --yes`（跳过确认，仅清理本地数据）、`uninstall.bat --deps`（同时卸载 Python 依赖）、`uninstall.bat --all`（清理后删除整个程序目录）。
- 也可以手动卸载：关闭本工具后直接删除项目目录即可（若曾选择安装依赖且不再需要，可执行 `python -m pip uninstall playwright PySide6 requests`）。

## 使用说明

- **顶部工具栏**：登录状态（点击可打开登录状态对话框）、年份选择、刷新按钮、加载状态。
- **信息栏**：左侧显示当前排名方式与已加载数量；右侧显示 ArtStation 报告的匹配作品总数与缓存状态。鼠标悬停可查看排序范围与缓存说明。
- **刷新**：清除当前年份的搜索页缓存，重新请求第 1 页并刷新作品详情（会重新访问 ArtStation）。
- **加载更多**：加载下一页（每页 24 件），自动去重；已获取的搜索页与详情直接走缓存。
- **作品卡片**：封面、名称、作者、点赞数、发布日期；点击进入详情页。
- **详情页**：返回列表、完整介绍、使用软件、标签、全部公开图片（点击放大，Esc 关闭）、打开 ArtStation 原页面。
- **图片查看器**：滚轮缩放（20%–800%）、按住左键拖动平移、双击复位。

### 登录状态（Edge）

- 本工具使用 **Microsoft Edge** 打开 ArtStation 登录页，由你在 Edge 窗口中手动输入账号密码登录。工具不会读取、保存或上传你的密码，也不会上传任何登录凭证。
- 登录会话由 Edge 自身保存在 **工具独立配置目录** `data/msedge_profile` 中（不是系统 Edge 的默认配置目录）。下次启动时，本工具用同一个配置目录启动 Edge，登录状态自动复用。
- 在登录状态对话框中点击“打开 Edge 登录页” → 在工具打开的 Edge 窗口中输入账号密码并点击 Sign in → 如弹出 “One more step / Please complete a security check”（ArtStation/Epic 的 hCaptcha 图片或动态验证，例如“选择运动方式不同的一项”“点选比标准皮鞋更重的物品”），请在该 Edge 窗口中手动完成验证（这是网站的人机验证，本工具不会自动求解或绕过）→ 登录成功后回到对话框点击“检测登录状态”。检测到登录后，顶部状态变为“已登录 · 用户名”。
- 如果验证框显示为空白或一直卡住，点击对话框中的“重新加载登录页”重新载入登录页（工具会重新把 Edge 窗口置前），待验证挂件渲染出来后再手动完成验证。
- 点击“退出登录”会清除工具独立 Edge 配置中的 Cookie 并回到游客模式，不影响你日常使用的系统 Edge。
- 如果之前登录过、但当前会话已失效（例如在 Edge 中退出或 Cookie 过期），启动或刷新时会提示“登录状态已失效，请重新登录”，公共作品数据仍可在游客模式下浏览。
- 工具以沙箱方式启动 Edge（不传 `--no-sandbox`），不会出现“你使用的是不受支持的命令行标志: --no-sandbox”的提示条；关闭工具时该 Edge 窗口会一起关闭。
- **为什么不能直接读取你日常 Edge 里已有的登录状态**：实测当前 Edge 版本会拒绝在默认配置目录上开启远程调试（日志为 `DevTools remote debugging requires a non-default data directory. Specify this using --user-data-dir.`），Playwright 无法用系统 Edge 的默认配置目录启动；同时 Edge 的 Cookie 采用 app-bound 加密并与原配置目录绑定，把配置复制到其他目录后 Cookie 会全部失效（实测登录状态丢失）。因此本工具只能采用“独立 Edge 配置目录 + 真实 Edge 窗口”的方式：第一次在工具打开的 Edge 窗口中登录一次，之后持续自动复用；工具不会读取或复制系统 Edge 的 Cookie 数据库。

### 排名范围与排序说明

- 排序由 ArtStation 搜索接口完成：`POST /api/v2/search/projects.json`，`sorting=likes`、`pro_first=0`（不优先展示 Pro/Studio 作品），空关键词 + `published_at` 的 `date_range` 年份过滤。
- 年份过滤在服务端按 UTC 时间戳完成，而作品发布时间使用作者本地时区，因此请求时前后各留 1 天缓冲，取得详情后再按 `published_at` 的年份精确筛选；成人内容（`is_adult_content` / `hide_as_adult`）会被过滤。被过滤的条目会在底部摘要中说明数量。
- 因此界面中的排名是 **ArtStation 搜索接口在该年份（或全部年份）、非 Pro 优先、过滤成人内容后的点赞数降序**，不是对本地已采集数据的二次排序。
- **分页上限**：ArtStation 搜索接口限制 `page × per_page ≤ 10000`。本工具每页 24 件，因此最多可持续加载到约 9,984 件（第 416 页）。这是外部接口限制，不是本工具人为设置的作品数量上限；到达上限时界面会明确提示。

### 数据来源与接口（调查结论）

以下接口均为 2026-12 在真实站点调查验证后使用，属于站点前端自用的非官方接口，未来可能变化：

| 用途 | 请求 | 说明 |
| --- | --- | --- |
| 登录状态 | `GET /api/v2/auth/user_data.json` | 以返回的用户 `id` 是否存在判断是否登录 |
| 公开校验令牌 | `POST /api/v2/csrf_protection/token.json` | 请求体 `{"create_csrf_token_request":"true"}`，取 `public_csrf_token` |
| 搜索（原生点赞排序） | `POST /api/v2/search/projects.json` | 请求头 `public-csrf-token`；`sorting=likes`、`pro_first=0`、`filters=[{field:"published_at", method:"date_range", value:[起,止]}]`（Unix 秒）；`per_page` 3–75；`page*per_page ≤ 10000` |
| 作品详情 | `GET /projects/{hash_id}.json` | 含 `likes_count`、`views_count`、`published_at`、`description`、`tags`、`software_items`、`assets` 等 |
| 公开作品页 | `GET /artwork/{hash_id}` | 用于加载作品的全部公开图片 |

- 搜索接口的条目只包含标题、作者、封面等摘要信息，**点赞数、浏览数、发布时间、介绍、软件、标签、图片列表只在详情接口中返回**，因此每件作品需要一次详情请求。
- 图片 CDN 对原图/大图有防盗链，直接下载会返回 403。工具的做法是：在已打开 ArtStation 同源页面的 Edge 中，用隐藏的同源 iframe 打开该作品的公开页面并逐步滚动，让浏览器按正常方式加载页面公开图片，同时保存浏览器已获取的图片响应到本地缓存用于展示。工具不解析或伪造任何签名 URL，也不下载非公开资源。
- 作品介绍按原文 HTML 展示，仅保留段落、换行、加粗、斜体、列表、引用、代码块与 http/https/mailto 链接等安全标签，移除脚本、样式、iframe 与内嵌图片。

### 缓存与请求节奏

| 项目 | 策略 |
| --- | --- |
| 搜索分页缓存 | SQLite `data/cache/artstation_cache.sqlite3`，有效期 6 小时；点“刷新”可强制更新当前年份 |
| 作品详情缓存 | 同一 SQLite，有效期 24 小时；点“刷新”时跳过详情缓存重新抓取 |
| 封面缓存 | `data/cache/images/`（按 URL 的 SHA-1 命名），内存 LRU + 磁盘缓存，最多 4 个并发下载 |
| 作品图片缓存 | 同上目录；同一作品再次打开直接读本地缓存 |
| 请求间隔 | 搜索请求至少间隔 2 秒；每件作品详情至少间隔 0.45 秒；图片仅在打开详情页时按需加载 |
| 并发 | 接口请求全部在同一个浏览器页面内串行执行，避免对站点造成压力 |

### 访问限制处理

| 情况 | 处理 |
| --- | --- |
| Cloudflare / Epic 人机验证（含新版 “One more step / Please complete a security check to continue” 页面；登录弹窗点击 Sign in 后出现的 hCaptcha 图片/动态验证；或接口 403 挑战页） | 暂停并弹窗提示，同时把 Edge 窗口置前；请在该窗口中手动完成安全验证（点击/勾选验证框、按页面提示选择图片等），页面进入 ArtStation 后点击“重试”（登录场景则完成验证并登录后点击“检测登录状态”）；不尝试自动求解或绕过。若验证挂件显示为空白框，点击“重试”或登录对话框中的“重新加载登录页”会重新加载页面让其重新渲染 |
| 网络连接被重置/超时（如 `net::ERR_CONNECTION_CLOSED`） | 打开页面时自动重试最多 3 次（间隔 1.5 秒）；仍失败则暂停并提示检查网络后点击“重试”，不会误判为“Edge 窗口被关闭”，也不会高频重试 |
| HTTP 429 请求过于频繁 | 立即暂停当前加载并提示等待几分钟后重试；不自动重试 |
| HTTP 403 访问被拒绝 | 暂停并提示稍后重试 |
| HTTP 401 需要登录 | 提示重新登录 |
| `page × per_page > 10000` | 提示已到达接口分页上限，禁用“加载更多” |
| 单件作品详情失败（404 等） | 跳过该作品并在底部摘要中显示跳过数量；其余作品正常展示 |

### 无法获取的字段

- 点赞数 / 浏览数 / 发布时间缺失：显示“未知”。
- 作者未填写使用软件或标签：显示“未知（作者未填写）”。
- 作者未填写作品介绍：显示“未知（作者未填写作品介绍）”。
- 作品没有公开图片：显示“未知（该作品没有公开图片）”。

## 项目结构

```text
.
├── main.py                  # 程序入口：日志、主题、主窗口
├── requirements.txt
├── install.bat / start.bat / uninstall.bat
├── app/
│   ├── config.py            # 路径、限速、缓存有效期、接口上限等常量
│   ├── models.py            # Project 数据模型、接口字段解析、HTML 清理、格式化
│   ├── cache.py             # SQLite 缓存（搜索分页 + 作品详情）
│   ├── browser_worker.py    # 工作线程：Edge 持久化上下文、登录、搜索/详情接口、图库图片捕获
│   ├── image_loader.py      # 封面下载与磁盘/内存缓存（QThreadPool）
│   └── ui/
│       ├── theme.py         # 深色主题 QSS
│       ├── widgets.py       # 卡片、流式网格、标签流式布局、图片控件等
│       ├── dialogs.py       # 登录状态对话框、访问限制提示框、图片查看器
│       ├── detail_view.py   # 作品详情页
│       └── main_window.py   # 主窗口：工具栏、分页加载、状态管理
├── tests/                   # 真实环境端到端测试与单元测试
└── docs/screenshots/        # 界面截图
```

- UI 线程只负责界面；所有 Playwright 操作在 `BrowserWorker(QThread)` 中串行执行，通过 Qt 信号与任务队列通信。
- 本地运行数据全部位于 `data/`（已被 `.gitignore` 忽略）：`cache/` 缓存、`msedge_profile/` 应用专用 Edge 配置、`settings.json` 登录状态摘要（仅用户名/显示名，不含凭证）、`logs/app.log` 日志。

## 测试

测试脚本会真实启动 Edge、访问 ArtStation 并写入本地缓存，需要网络与已安装的依赖：

```bat
python tests\test_units.py          # 单元测试：字段解析、HTML 清理、错误映射、缓存（不联网）
python tests\test_worker_e2e.py     # 工作线程端到端：真实采集 2 页、校验点赞降序/年份/字段、缓存复用、图库图片
python tests\test_login_flow.py     # 登录流程：游客模式、打开登录页、检测登录、退出登录、登录失效提示
python tests\test_browser_recovery.py  # 关闭工具打开的 Edge 窗口后，自动重启 Edge 并恢复登录页/加载
python tests\test_ui_smoke.py       # 界面端到端：网格、详情页、图片查看器、登录对话框、429 提示、加载更多（含截图）
python tests\test_year_switch.py    # 年份切换（上一年度 / 全部年份）与刷新
```

本次开发环境（2026-12-23）的实际测试结果：

- 当前年度（2026）第 1 页：21 件（24 条原始结果中过滤 3 条成人内容/年份边界），点赞序列 5693 → 3493 严格降序；第 2 页首条 3447，跨页降序正确。
- 上一年度（2025）：22 件，首条 10,159 赞；全部年份：24 件，首条 26,895 赞（2019 年），覆盖 2017–2024 年。
- 第 1 页重复请求命中缓存（约 0.3 秒返回，未重复请求搜索接口）；刷新后重新抓取（约 11 秒）。
- 详情页图库：7 张 / 12 张 / 23 张图片全部通过同源 iframe 捕获并写入磁盘缓存，再次打开直接读缓存。
- 登录流程：游客模式、打开 Edge 登录页、检测登录、退出登录、登录失效提示均通过（未使用任何真实账号密码进行自动化登录）。
- 浏览器恢复：结束工具打开的 Edge 进程后再次点击“打开 Edge 登录页”，工作线程自动重启 Edge（同一配置目录）并成功打开登录页，随后检测登录与加载作品均正常。

## 已知限制（V0.1 范围）

- 仅支持 Windows 桌面（依赖本机 Edge 与 Qt）。
- 不能直接复用日常 Edge 中已有的登录状态：Edge 不允许自动化工具在默认配置目录上启用远程调试，且 Cookie 与原配置目录绑定、无法通过复制配置带走登录状态。请在工具打开的 Edge 窗口中登录一次（登录会话保存在 `data/msedge_profile`，之后自动复用）。
- 登录时必须由你在 Edge 窗口中完成人机验证：实测点击 Sign in 后 ArtStation/Epic 会弹出 “One more step / Please complete a security check to continue” 页面并给出 hCaptcha 图片/动态验证题（如选择运动方式不同的一项、点选比标准皮鞋更重的物品）。这类验证必须由真人在 Edge 窗口中作答，本工具不会自动求解或绕过；验证通过并登录成功后会话会保存并自动复用。若验证挂件显示为空白或卡住，请点击登录对话框中的“重新加载登录页”。
- 首次启动或长时间未访问时，ArtStation 可能对工具窗口弹出 Cloudflare 人机验证；按提示在 Edge 窗口中手动完成验证即可继续，工具不会尝试绕过。
- 作品详情逐件获取，每页首次加载约 10–13 秒；这是为了控制请求频率。
- 图片加载依赖 Edge 中打开作品公开页面并滚动触发懒加载，作品图片很多或网络较慢时可能有个别图片未能加载，界面会提示数量并提供“重试加载图片”按钮。
- 搜索接口的“全部年份”最多可浏览到接口分页上限（约 9,984 件），并非全站全部作品。
- ArtStation 接口为站点前端使用的非官方接口，若站点改版可能需要调整 `app/browser_worker.py` 中的请求参数。
- 本版本不包含：收藏夹、AI 分析、中文翻译、数据统计、高级筛选、批量下载、数据导出、复杂数据库管理（按 V0.1 需求刻意不做）。

## 免责声明

- 本项目为个人学习与自用工具，与 ArtStation 无任何关联，也未获得其认可或授权。
- 所有作品数据与图片版权归原作者及 ArtStation 所有；请遵守 ArtStation 的服务条款与访问限制，合理控制请求频率，不要将获取的数据用于商业用途或大规模抓取。
- 使用本工具产生的任何后果由使用者自行承担。

## License

[MIT](LICENSE)
