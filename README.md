# Campus Wiki 校园论坛 + CAS 项目库

这是一个前后端分离的校园项目展示原型，包含首页公告、CAS 项目库、项目筛选、资源中心、活动照片和项目详情。

## 技术栈

- 前端服务：静态 HTML + CSS + JavaScript，运行在 `frontend_server.py`
- 后端服务：FastAPI + Uvicorn，运行在 `backend/main.py`
- 数据库：SQLite（Python 标准库，无需单独安装数据库服务）
- 接口文档：`docs/API.md` 和 FastAPI 自动文档 `/docs`

## 目录结构

```text
Campus Wiki/
├── frontend_server.py     # 前端静态文件服务
├── backend/
│   ├── main.py            # FastAPI 路由和 CORS 配置
│   ├── config.py          # 环境变量配置
│   ├── database.py        # SQLite 连接与自动初始化
│   ├── projects.py        # 项目查询和数据格式化
│   ├── resources.py       # 资源中心和活动照片查询
│   └── schemas.py         # API 响应模型
├── public/
│   ├── index.html         # 首页
│   ├── projects.html      # CAS 项目库
│   ├── resources.html     # 资源中心
│   ├── detail.html        # 项目详情
│   ├── css/styles.css
│   └── js/
│       ├── config.js      # 前端 API 地址配置
│       ├── api.js         # Fetch 封装和通用渲染
│       ├── index.js
│       ├── projects.js
│       ├── resource-ui.js # 前后台共用的资源卡片与排序
│       ├── resources.js
│       └── detail.js
├── docs/API.md            # 详细接口文档
├── docs/DATABASE.md       # 数据库结构文档
├── scripts/
│   ├── init_linux.sh          # 同时初始化前后端
│   ├── init_frontend_linux.sh # 仅初始化前端
│   └── init_backend_linux.sh  # 仅初始化后端
├── sql/schema.sql         # 只创建 SQLite 结构的初始化脚本
├── requirements-frontend.txt # 前端静态服务依赖
└── requirements.txt          # 后端及一键部署依赖
```

## Linux 部署

需要 Linux、systemd 和当前用户可调用的 Conda。脚本不使用 root，会把服务安装到
`~/.config/systemd/user/`。先检查 `.env.example`，再按部署方式选择一个入口。

在同一台服务器部署前后端：

```bash
cp .env.example .env
# 填写 Accounts 客户端密钥、回调地址、站点域名和容量限制
bash scripts/init_linux.sh
```

仅部署后端：

```bash
cp .env.example .env
# 设置 OIDC、后端端口、CORS、PUBLIC_MEDIA_BASE_URL、数据库路径等配置
bash scripts/init_backend_linux.sh
```

仅部署前端：

```bash
cp .env.example .env
# 分机部署时必须把 FRONTEND_API_BASE_URL 设置为后端的完整 /api 地址
bash scripts/init_frontend_linux.sh
```

三个脚本均可重复执行，并会：

- 三个入口都会创建或复用 `.env` 中 `CONDA_ENV_NAME` 指定的 Conda 环境；
- 后端入口安装 `requirements.txt`、校验 `OIDC_CLIENT_SECRET`、初始化数据库，
  并只创建和启动 `<前缀>-api.service`；
- 前端入口只安装 `requirements-frontend.txt`，并只创建和启动
  `<前缀>-frontend.service`，不会初始化数据库或操作 API 服务；
- 原 `init_linux.sh` 保持一键部署行为，同时创建并启动两个服务。

脚本只操作当前入口负责的服务，不会停止或删除之前部署的另一项服务。前后端分机部署时，
前端服务器的 `FRONTEND_API_BASE_URL` 必须设置为后端的完整 API 前缀，例如
`https://api.example.com/api`；后端服务器的 `CORS_ORIGINS` 必须包含前端页面来源，例如
`https://wiki.example.com`，并把 `PUBLIC_MEDIA_BASE_URL` 设置为后端的 `/media` 地址，例如
`https://api.example.com/media`。

常用维护命令：

```bash
systemctl --user status nethub-campus-wiki-api nethub-campus-wiki-frontend
systemctl --user restart nethub-campus-wiki-api nethub-campus-wiki-frontend
journalctl --user -u nethub-campus-wiki-api -u nethub-campus-wiki-frontend -f
```

systemd 用户服务默认在用户登录后运行。如果还需要“服务器重启后、用户未登录也自动运行”，
由系统管理员执行 `loginctl enable-linger <Linux用户名>`。初始化脚本只提示该操作，避免暗中提权。

## `.env` 配置

所有需要随部署调整的运行参数都列在 `.env.example`，包括：

- 初始化：`CONDA_ENV_NAME`、`PYTHON_VERSION`、`SYSTEMD_SERVICE_PREFIX`；
- 服务：`API_HOST`、`API_PORT`、`API_RELOAD`、`FRONTEND_HOST`、`FRONTEND_PORT`、`WIKI_STATIC_CACHE_SECONDS`；
- 浏览器访问：`FRONTEND_API_BASE_URL`、`PUBLIC_MEDIA_BASE_URL`、`CORS_ORIGINS`；
- SQLite：`DATABASE_PATH`、连接超时和 busy timeout；
- 认证：Accounts Issuer/客户端信息、精确回调地址、Cookie 和本地会话有效期；
- 文件处理：上传/导入大小、照片缓存、缩略图尺寸/质量/超时；

环境变量优先于 `.env` 中的同名值。修改配置后需要重启对应服务。资源类型、允许的
文件扩展名和导入格式版本属于程序/安全契约，不作为部署开关。

`FRONTEND_HOST=0.0.0.0` 使前端监听所有网卡。`FRONTEND_API_BASE_URL` 是浏览器实际请求的后端 API 前缀，必须包含 `/api`，例如 `https://api.example.com/api`。使用 `frontend_server.py` 启动前端时，`/js/config.js` 会动态生成；如果不填写，API 地址会自动使用当前页面的主机名和 `API_PORT`，因此从其他设备通过局域网 IP 打开时无需再改 API 地址。

`WIKI_STATIC_CACHE_SECONDS` 默认是 `0`，方便本地开发立即看到静态文件改动。生产环境可设为 `300`，让浏览器缓存 CSS、JS、图标等文件五分钟；HTML、运行时 `/js/config.js`、错误响应和视频仍不缓存。部署静态文件更新时，应保持页面资源 URL 中的版本参数同步更新。

`PUBLIC_MEDIA_BASE_URL` 是后端公开图片和视频的浏览器访问前缀。分机部署时应设置为后端地址，例如 `https://api.example.com/media`。FastAPI 会直接从后端的 `public/` 目录发送这些媒体文件，相关接口也会返回该前缀下的绝对 URL。PDF、压缩包和 Office 文档不会通过 `/media` 公开，仍使用 `/api/files` 完成登录鉴权下载。

`CORS_ORIGINS` 是允许访问后端的前端页面来源。Cookie 会话要求这里填写明确的协议、域名和端口，不允许 `*`，例如 `https://wiki.example.com`。前后端分离部署时，需要同时修改：

- 前端请求后端：`FRONTEND_API_BASE_URL=https://后端域名/api`
- 后端媒体直出：`PUBLIC_MEDIA_BASE_URL=https://后端域名/media`
- 后端允许前端跨域：`CORS_ORIGINS=https://前端域名`

先在 NetHub Accounts 服务器注册 Wiki 客户端；回调地址必须与 `.env` 的 `OIDC_REDIRECT_URI` 完全一致：

```bash
python -m app.cli register-client \
  --client-id campus-wiki \
  --name "Campus Wiki" \
  --redirect-uri https://wiki.example.com/api/auth/callback \
  --launch-uri https://wiki.example.com/ \
  --backchannel-logout-uri https://wiki.example.com/api/auth/backchannel-logout
```

命令只显示一次客户端密钥。把它写入 Wiki 的 `OIDC_CLIENT_SECRET`，不要提交到 Git。公网部署还必须设置 `AUTH_COOKIE_SECURE=true`。后端会拒绝空或不足 32 字节的客户端密钥。

同域名部署时可由 Caddy 把业务 API 和媒体请求转给后端，其余页面转给前端：

```caddyfile
wiki.example.com {
    encode zstd gzip
    handle /api/* {
        reverse_proxy 127.0.0.1:3100
    }
    handle /media/* {
        reverse_proxy 127.0.0.1:3100
    }
    handle /docs* {
        reverse_proxy 127.0.0.1:3100
    }
    handle /openapi.json {
        reverse_proxy 127.0.0.1:3100
    }
    handle {
        reverse_proxy 127.0.0.1:3200
    }
}
```

对应配置为 `FRONTEND_API_BASE_URL=https://wiki.example.com/api`、`FRONTEND_BASE_URL=https://wiki.example.com`、`CORS_ORIGINS=https://wiki.example.com`、`PUBLIC_MEDIA_BASE_URL=https://wiki.example.com/media` 和 `OIDC_REDIRECT_URI=https://wiki.example.com/api/auth/callback`。

### 首次启用

数据库路径指向新文件。后端按 sql/schema.sql 创建 v21 数据库。保留旧库以供回滚，不执行迁移。生产使用 HTTPS、明确的 CORS 来源与 AUTH_COOKIE_SECURE=true。各站审计由 Accounts 统一采集。

## 手动开发运行

未使用 Linux 初始化脚本时，建议使用 Conda：

```bash
conda create -n nethub-campus-wiki python=3.12 -y
conda activate nethub-campus-wiki
python -m pip install -r requirements.txt
cp .env.example .env
# 使用 Accounts 注册的测试客户端填写 OIDC_CLIENT_SECRET
```

无需安装或启动数据库服务。后端首次启动时会自动创建
`DATABASE_PATH` 指向的 SQLite 文件，并执行 `sql/schema.sql` 写入表结构、
再执行 `sql/migrations/*.sql`。初始化不会插入业务数据，也不会创建账号。

如需重新初始化本地数据，请先停止后端并备份或删除 SQLite 文件，再启动后端。

Wiki 不会把首个访问者自动设为管理员。可在首次登录前把明确的中央 `sub` 写入 `WIKI_ADMIN_AUTH_SUBS`；也可让该用户先登录一次，再执行：

```bash
python -m backend.grant_admin --auth-sub <中央账号sub>
```

中央系统管理员身份不会自动成为 Wiki 管理员，Wiki 的角色始终在本地管理。

启动后端 API 服务（监听地址、端口和 reload 均读取 `.env`）：

```bash
python -m backend.main
```

后端地址：

- API 健康检查：http://127.0.0.1:3100/api/health
- 自动接口文档：http://127.0.0.1:3100/docs

另开一个终端启动前端：

```bash
python frontend_server.py
```

前端地址：

- 首页：http://127.0.0.1:3200/
- CAS 项目库：http://127.0.0.1:3200/projects.html

其他设备请使用运行此项目的电脑实际 IP，例如 `http://192.168.1.20:3200/`。`0.0.0.0` 是服务端的监听地址，不是供其他设备访问的目标地址。Windows 防火墙也需允许 Python 或 3100/3200 端口的入站连接。

如果后端端口或域名变化，修改 `.env` 中的 `FRONTEND_API_BASE_URL`，然后重启前端服务。后端的 `CORS_ORIGINS` 也要包含当前前端页面的来源，否则浏览器会拦截跨域请求。

## 数据库结构

以 sql/schema.sql 为准。Wiki 仅缓存 sub、username、nickname 并维护本地角色和业务数据。个人主页、用户搜索、私信、评论、点赞、举报、认领和成员投稿均已移除。公告、资源与项目动态由管理员维护。

## 代码规范

- 后端只负责 API、数据访问和响应模型，不再托管前端页面。
- 前端只负责页面渲染和用户交互，通过 `public/js/api.js` 调用后端。
- 环境差异和可调运行参数通过 `.env` 配置；前端运行时的 `/js/config.js` 由 `frontend_server.py` 根据 `.env` 生成。
- API 响应统一使用 JSON；项目列表和详情都返回 `{ "data": ... }`。
- 需要登录的接口使用后端签发的 HttpOnly Cookie；前端请求统一带 `credentials: 'include'`，JavaScript 不接触会话 token。
- 数据库访问集中在 `backend/database.py`、`backend/auth.py`、`backend/projects.py` 和 `backend/resources.py`，路由层不直接拼装业务数据。
- CSS 使用稳定尺寸和明确布局，导航位于网站名右侧，移动端自动换行。
- 更详细的团队代码规范见 [docs/CODE_STYLE.md](docs/CODE_STYLE.md)。

## 接口文档

详细接口见 [docs/API.md](docs/API.md)。运行后端后，也可以访问 FastAPI 自动生成的 OpenAPI 文档：

```text
http://127.0.0.1:3100/docs
```

数据库表结构、字段含义、示例值和表关系见 [docs/DATABASE.md](docs/DATABASE.md)。

## 管理后台

后台入口：

```text
http://127.0.0.1:3200/admin.html
```

后台只允许 Wiki 本地 `role = admin` 的用户访问。项目不提供默认管理员或“首用户管理员”；使用 `WIKI_ADMIN_AUTH_SUBS` 或 `backend.grant_admin` 按明确的中央 `sub` 授权，之后可在后台调整已访问成员的角色。

管理员登录后可以：

- 查看和编辑已访问 Wiki 的本地成员，并调整 `admin/user` 角色和启用状态；账号创建、密码与中央停用由 Accounts 管理。
- 在文件管理栏目浏览 `public/` 目录，在当前目录新建文件夹、上传单个文件，或直接上传并保留内部结构的整个文件夹。
- 在“数据导入/导出”栏目以 JSON v2 整体迁移 CAS 项目、成员联系方式、项目动态、普通资源和活动照片；进入任一项目或资源的编辑弹窗后也可单独导出。导入前会整批校验，每次导入都创建新记录，不覆盖已有内容；CAS 项目只记录资源目录和目录内相对图片路径，不包含实体文件。
- 新建 CAS 项目时填写名称、分类、年份、`public/CAS/` 下的项目资源目录、简介和 CAS 三要素，不填写负责人。图标使用项目目录内固定的 `icon.*` 文件。创建后从项目行进入后台详情，在成员区域管理人员和联系方式；动态可选择项目目录中的已有照片，也可直接多图上传到自动创建的 `updates/<动态ID>/` 子目录。项目不再单独维护照片/视频。正式前台详情页只负责展示。拖拽 CAS 项目库左侧分类可调整分类顺序，分类顺序会同步影响前台项目库。
- 新建、编辑和删除资源中心资源；后台资源管理与前台共同调用 `public/js/resource-ui.js` 渲染资源卡片、活动卡片并执行排序，同时复用同一套筛选条、左侧分类和右侧内容布局。后台只在卡片关键位置叠加“编辑”按钮；点击卡片主体仍进入正式详情页，但以后台预览模式打开，不增加公开热度。
- “老师驾到”属于资源中心固定分类。在资源管理中选中该分类后，新建资源表单会默认选择“老师驾到”；表单仍提供分类下拉框，选择分类后会在同一弹窗内立即切换并绑定对应字段模板，避免分类值与表单格式错位。名称、年份和视频文件/URL 必填，简介与封面选填。填写封面时会优先用于卡片和播放器，未填写时本地视频使用自动提取的第一帧。视频仅在详情页公开播放，不要求登录，也不计作下载。
- 资源中心左侧类型及顺序固定；“活动照片”分类下的左侧活动列表仍可拖拽调整顺序。
- 在资源管理中选择“活动照片”分类后，会显示左侧活动筛选、右侧活动卡片和活动照片平铺页；进入某个活动后，可在活动标题/描述区域编辑活动。
- 普通资源和活动照片都只手动填写 URL，或浏览 `public/` 选择已有文件/文件夹；活动照片通过 `photoDir` 绑定到 `public/` 下的文件夹，后台不再单张编辑照片。
- 在“公告与留言”中创建、编辑、置顶、归档或永久删除公告，并处理公告、项目和资源下的留言举报。

默认上传文件可以保存到：

```text
public/uploads/
```

也可以在后台文件管理中选择 `public/` 下其他子目录作为上传目标。上传文件夹时会保留顶层文件夹名称、文件名和内部目录结构；若当前目录已经存在同名文件夹，系统会拒绝合并，以免覆盖原文件。资源地址可以引用具体文件 URL，也可以引用目录 URL，例如 `/uploads/activity-2026/`。

前端静态服务会直接放行图片和视频文件，保证照片、Yearbook 页面和“老师驾到”视频可以匿名查看；视频等公开静态文件支持 HTTP Range 分段读取和快进。服务会拒绝直接访问 `.pdf`、`.zip`、`.rar`、`.7z`、Office 文档等下载型文件。下载这类文件应走后端 `/api/files/{file_path}`，由登录状态校验后作为附件返回。

数据库查看器和在线修复结构功能已经删除。结构变更应通过版本化迁移脚本完成；当前首次建库统一执行 `sql/schema.sql`。

后端启动时会在初始化脚本之后按编号执行 `sql/migrations/*.sql`。现有数据库会依次应用后续迁移，最终升级到 `user_version = 15`。其中 002 会回填项目成员档案，003 会建立公告和通用留言表，004 会移除已经由代码固定定义的资源分类表，005 会为项目成员关系增加联系方式字段，006 会移除旧消息请求状态并统一私信会话，007 会建立回复与点赞通知表且不回填历史互动，008 会增加 CAS 项目资源目录并把可识别的旧动态图片 URL 转为相对路径，009 会降权并禁用仍在使用公开初始密码哈希的旧默认管理员，010—011 增加用户注销、公告状态和旧认证限流能力，012 统一 CAS 成员中英文姓名顺序，013 增加活动照片可选封面，014 接入 Accounts 并停用旧开发账号，015 允许同一账号绑定多个 CAS 成员档案。

`sortOrder` 表示人工排序权重，数字越小越靠前。后台拖拽会自动维护为 `10, 20, 30...`；当前用于 CAS 项目分类和活动列表，不用于固定资源类型、普通项目、普通资源卡片或单张照片卡片。

后端上传接口依赖 `python-multipart`，安装依赖时请执行：

```bash
python3 -m pip install -r requirements.txt
```
