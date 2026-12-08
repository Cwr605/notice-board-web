# 通知公告工作台（Web 版）

一个可以直接在浏览器里用的通知公告管理界面：发布公告、置顶、分类、搜索、编辑、删除，数据存在本地
SQLite 里，关掉浏览器再打开还在。

**零第三方依赖**：后端只用 Python 3 标准库（`http.server` + `sqlite3`），前端是原生 HTML/CSS/JS，
不需要 Node、不需要 npm install、不需要构建。

## 快速开始

```
双击 run.bat
```

或者命令行：

```bat
cd notice-web
python app.py
```

然后浏览器打开 <http://127.0.0.1:8000>。

> 第一次启动会自动建库并写入三条示例公告，所以打开就能看到界面。

## 功能

| 功能 | 说明 |
| --- | --- |
| 公告列表 | 置顶优先，其次按发布时间倒序 |
| 发布 / 编辑 | 标题 ≤ 80 字、正文 ≤ 2000 字，带实时字数 |
| 置顶 | 一键置顶 / 取消，置顶项排最前并高亮 |
| 分类 | 教务 / 活动 / 社团 / 事务 / 其他，侧栏按分类筛选并显示数量 |
| 搜索 | 标题与正文模糊搜索，输入即筛（250ms 防抖） |
| 删除 | 二次确认，删除后列表与统计同步刷新 |
| 统计 | 公告总数、置顶数、近 7 天新增、当前筛选结果 |

## 接口约定

所有接口返回 JSON；出错时统一返回 `{"error": {"code": "...", "message": "..."}}`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/notices?q=&category=&sort=` | 列表（`sort` 取 `pinned` 或 `new`） |
| POST | `/api/notices` | 新建，成功返回 201 |
| GET | `/api/notices/{id}` | 详情，不存在返回 404 `NOTICE_NOT_FOUND` |
| PUT | `/api/notices/{id}` | 修改（支持只传部分字段） |
| DELETE | `/api/notices/{id}` | 删除，成功返回 `{"deleted": id}` |
| GET | `/api/stats` | 统计：总数、置顶数、近 7 天、分类分布 |
| GET | `/api/meta` | 分类枚举与长度上限 |

错误码：`TITLE_REQUIRED`、`CONTENT_REQUIRED`、`TITLE_TOO_LONG`、`CONTENT_TOO_LONG`、
`CATEGORY_INVALID`、`PINNED_INVALID`、`BODY_INVALID`、`NOTICE_NOT_FOUND`、`NOT_FOUND`。

## 目录结构

```
notice-web/
├── app.py               后端：静态文件服务 + REST 接口 + SQLite 读写
├── web/
│   ├── index.html       页面结构（侧栏 / 统计卡 / 列表 / 弹窗）
│   ├── style.css        样式（含响应式，窄屏隐藏侧栏）
│   └── app.js           前端逻辑（请求封装、渲染、筛选、增删改）
├── docs/
│   ├── 接口契约.md      前后端唯一约定：字段、类型、错误码
│   └── 工具边界.md      允许/禁止调用的能力清单与拒绝规范
├── tests/
│   ├── smoke_test.py    冒烟测试（主路径 + 异常路径，20 项）
│   ├── contract_test.py 契约测试（字段/类型/错误结构，58 项）
│   └── _server.py       测试用的临时服务与断言工具
├── CONTEXT.md           项目上下文（目标 / 现状 / 约定 / 不做）
├── run.bat              一键启动并打开浏览器
├── .gitignore           忽略数据库与缓存
└── README.md
```

## 测试

```bat
python tests\smoke_test.py      :: 冒烟测试：主路径 + 非法输入，20 项
python tests\contract_test.py   :: 契约测试：字段名、类型、错误结构，58 项
```

两个脚本都会自己起一个临时端口的实例、用临时数据库，跑完自动清理，不会污染 `data/notice.db`。
全部通过时退出码为 0。

## 数据模型

```sql
CREATE TABLE notices (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL,
    content    TEXT    NOT NULL,
    category   TEXT    NOT NULL DEFAULT '教务',
    pinned     INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL,
    updated_at TEXT    NOT NULL
);
```

- 时间统一按东八区存成 `YYYY-MM-DD HH:MM:SS` 文本，排序和比较都靠字符串顺序即可
- `created_at` 建了索引，列表按时间倒序不会全表扫描
- 数据库文件在 `data/notice.db`，已加入 `.gitignore`，不进仓库

## 已知取舍

- 单机使用，没有登录与权限控制（课程作业范围内不需要）
- 搜索用 `LIKE`，数据量到几万条时应换成 FTS5 全文索引
- 没有分页，一次返回全部；公告很多时需要加分页参数
