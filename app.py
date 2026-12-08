"""
通知公告工作台 —— 后端服务

零第三方依赖，只用 Python 3 标准库：
  * http.server  提供 HTTP 服务
  * sqlite3      数据持久化到 data/notice.db
  * json         接口序列化

启动：python app.py            （默认 http://127.0.0.1:8000）
     python app.py --port 9000

接口约定（错误一律返回 {"error": {"code": ..., "message": ...}}）：
  GET    /api/notices?q=&category=&status=   列表
  POST   /api/notices                        新建
  GET    /api/notices/<id>                   详情
  PUT    /api/notices/<id>                   修改
  DELETE /api/notices/<id>                   删除
  GET    /api/stats                          统计
  GET    /api/meta                           分类枚举
"""

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
DATA_DIR = os.path.join(BASE_DIR, "data")
# 测试时可用环境变量指向临时库，避免污染正式数据
DB_PATH = os.environ.get("NOTICE_DB") or os.path.join(DATA_DIR, "notice.db")

CATEGORIES = ["教务", "活动", "社团", "事务", "其他"]
MAX_TITLE = 80
MAX_CONTENT = 2000

CST = timezone(timedelta(hours=8))


# ---------------------------------------------------------------- 数据库

def now_str():
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = connect()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS notices (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            title      TEXT    NOT NULL,
            content    TEXT    NOT NULL,
            category   TEXT    NOT NULL DEFAULT '教务',
            pinned     INTEGER NOT NULL DEFAULT 0,
            created_at TEXT    NOT NULL,
            updated_at TEXT    NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_notices_created ON notices(created_at DESC);
        """
    )
    conn.commit()
    if conn.execute("SELECT COUNT(*) FROM notices").fetchone()[0] == 0:
        seed(conn)
    conn.close()


def seed(conn):
    """首次启动写入三条示例数据，方便直接看到工作台的样子。"""
    samples = [
        ("关于召开本学期第一次班会的通知", "本周五下午 16:00 在 3 号楼 201 教室召开班会，请全体同学准时参加，"
                                       "班委做好签到记录。", "教务", 1),
        ("社团招新宣讲会", "本周六下午两点在体育馆一楼举行社团招新宣讲，欢迎感兴趣的同学到场了解。", "社团", 0),
        ("图书馆闭馆时间调整", "自下月起，图书馆周末闭馆时间由 21:30 调整为 20:00，请合理安排自习时间。", "事务", 0),
    ]
    ts = now_str()
    for title, content, category, pinned in samples:
        conn.execute(
            "INSERT INTO notices(title, content, category, pinned, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (title, content, category, pinned, ts, ts),
        )
    conn.commit()


def row_to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "category": row["category"],
        "pinned": bool(row["pinned"]),
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


# ---------------------------------------------------------------- 业务校验

class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def clean_text(value, field, limit, required=True):
    if value is None:
        if required:
            raise ApiError(400, f"{field.upper()}_REQUIRED", f"{field} 不能为空")
        return ""
    if not isinstance(value, str):
        raise ApiError(400, f"{field.upper()}_INVALID", f"{field} 必须是字符串")
    text = value.strip()
    if required and not text:
        raise ApiError(400, f"{field.upper()}_REQUIRED", f"{field} 不能为空")
    if len(text) > limit:
        raise ApiError(400, f"{field.upper()}_TOO_LONG", f"{field} 最多 {limit} 个字")
    return text


def validate_payload(payload, partial=False):
    data = {}
    if not isinstance(payload, dict):
        raise ApiError(400, "BODY_INVALID", "请求体必须是 JSON 对象")

    if not partial or "title" in payload:
        data["title"] = clean_text(payload.get("title"), "title", MAX_TITLE)
    if not partial or "content" in payload:
        data["content"] = clean_text(payload.get("content"), "content", MAX_CONTENT)

    if not partial or "category" in payload:
        category = payload.get("category") or "教务"
        if category not in CATEGORIES:
            raise ApiError(400, "CATEGORY_INVALID", f"分类必须是：{'、'.join(CATEGORIES)}")
        data["category"] = category

    if not partial or "pinned" in payload:
        pinned = payload.get("pinned", False)
        if not isinstance(pinned, bool):
            raise ApiError(400, "PINNED_INVALID", "pinned 必须是 true 或 false")
        data["pinned"] = pinned

    return data


# ---------------------------------------------------------------- 请求处理

class Handler(BaseHTTPRequestHandler):
    server_version = "NoticeBoard/1.0"

    # ---- 基础工具

    def log_message(self, fmt, *args):
        sys.stdout.write("%s  %s\n" % (datetime.now(CST).strftime("%H:%M:%S"), fmt % args))

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, code, message):
        self.send_json(status, {"error": {"code": code, "message": message}})

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 1_000_000:
            raise ApiError(413, "BODY_TOO_LARGE", "请求体过大")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            raise ApiError(400, "BODY_INVALID", "请求体不是合法的 JSON")

    # ---- 路由

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        try:
            if path.startswith("/api/"):
                self.handle_api(method, path, query)
            else:
                self.serve_static(path)
        except ApiError as e:
            self.send_error_json(e.status, e.code, e.message)
        except Exception as e:  # 兜底，避免线程直接崩掉
            self.send_error_json(500, "INTERNAL_ERROR", str(e))

    # ---- 静态文件

    def serve_static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        target = os.path.normpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if not target.startswith(WEB_DIR) or not os.path.isfile(target):
            self.send_error(404, "Not Found")
            return
        ext = os.path.splitext(target)[1].lower()
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".ico": "image/x-icon",
        }.get(ext, "application/octet-stream")
        with open(target, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---- 接口

    def handle_api(self, method, path, query):
        m = re.match(r"^/api/notices/(\d+)$", path)

        if path == "/api/meta" and method == "GET":
            return self.send_json(200, {"categories": CATEGORIES,
                                        "maxTitle": MAX_TITLE, "maxContent": MAX_CONTENT})

        if path == "/api/stats" and method == "GET":
            return self.api_stats()

        if path == "/api/notices" and method == "GET":
            return self.api_list(query)

        if path == "/api/notices" and method == "POST":
            return self.api_create()

        if m and method == "GET":
            return self.api_detail(int(m.group(1)))

        if m and method == "PUT":
            return self.api_update(int(m.group(1)))

        if m and method == "DELETE":
            return self.api_delete(int(m.group(1)))

        raise ApiError(404, "NOT_FOUND", "接口不存在")

    def api_stats(self):
        conn = connect()
        try:
            total = conn.execute("SELECT COUNT(*) FROM notices").fetchone()[0]
            pinned = conn.execute("SELECT COUNT(*) FROM notices WHERE pinned=1").fetchone()[0]
            week = conn.execute(
                "SELECT COUNT(*) FROM notices WHERE created_at >= ?",
                ((datetime.now(CST) - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"),),
            ).fetchone()[0]
            by_cat = {
                r["category"]: r["c"]
                for r in conn.execute(
                    "SELECT category, COUNT(*) AS c FROM notices GROUP BY category")
            }
        finally:
            conn.close()
        self.send_json(200, {"total": total, "pinned": pinned,
                             "last7days": week, "byCategory": by_cat})

    def api_list(self, query):
        keyword = (query.get("q") or [""])[0].strip()
        category = (query.get("category") or [""])[0].strip()
        sort = (query.get("sort") or ["pinned"])[0]

        # 后端兜底校验：不信任前端传来的任何筛选参数
        if len(keyword) > 50:
            raise ApiError(400, "QUERY_TOO_LONG", "关键词最多 50 个字")
        if category and category not in CATEGORIES:
            raise ApiError(400, "CATEGORY_INVALID", f"分类必须是：{'、'.join(CATEGORIES)}")
        if sort not in ("pinned", "new"):
            raise ApiError(400, "SORT_INVALID", "排序只支持 pinned 或 new")

        sql = "SELECT * FROM notices WHERE 1=1"
        params = []
        if keyword:
            sql += " AND (title LIKE ? OR content LIKE ?)"
            like = f"%{keyword}%"
            params += [like, like]
        if category:
            sql += " AND category = ?"
            params.append(category)

        if sort == "new":
            sql += " ORDER BY created_at DESC, id DESC"
        else:
            sql += " ORDER BY pinned DESC, created_at DESC, id DESC"

        conn = connect()
        try:
            rows = conn.execute(sql, params).fetchall()
        finally:
            conn.close()
        self.send_json(200, {"items": [row_to_dict(r) for r in rows], "total": len(rows)})

    def api_detail(self, notice_id):
        conn = connect()
        try:
            row = conn.execute("SELECT * FROM notices WHERE id=?", (notice_id,)).fetchone()
        finally:
            conn.close()
        if row is None:
            raise ApiError(404, "NOTICE_NOT_FOUND", "公告不存在")
        self.send_json(200, row_to_dict(row))

    def api_create(self):
        payload = self.read_json()
        data = validate_payload(payload)
        ts = now_str()
        conn = connect()
        try:
            cur = conn.execute(
                "INSERT INTO notices(title, content, category, pinned, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (data["title"], data["content"], data["category"], int(data["pinned"]), ts, ts),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM notices WHERE id=?", (cur.lastrowid,)).fetchone()
        finally:
            conn.close()
        self.send_json(201, row_to_dict(row))

    def api_update(self, notice_id):
        payload = self.read_json()
        data = validate_payload(payload, partial=True)

        conn = connect()
        try:
            row = conn.execute("SELECT * FROM notices WHERE id=?", (notice_id,)).fetchone()
            if row is None:
                raise ApiError(404, "NOTICE_NOT_FOUND", "公告不存在")

            merged = row_to_dict(row)
            merged.update(data)
            conn.execute(
                "UPDATE notices SET title=?, content=?, category=?, pinned=?, updated_at=?"
                " WHERE id=?",
                (merged["title"], merged["content"], merged["category"],
                 int(merged["pinned"]), now_str(), notice_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM notices WHERE id=?", (notice_id,)).fetchone()
        finally:
            conn.close()
        self.send_json(200, row_to_dict(row))

    def api_delete(self, notice_id):
        conn = connect()
        try:
            cur = conn.execute("DELETE FROM notices WHERE id=?", (notice_id,))
            conn.commit()
            if cur.rowcount == 0:
                raise ApiError(404, "NOTICE_NOT_FOUND", "公告不存在")
        finally:
            conn.close()
        self.send_json(200, {"deleted": notice_id})


def main():
    parser = argparse.ArgumentParser(description="通知公告工作台")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    init_db()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"通知公告工作台已启动：http://{args.host}:{args.port}")
    print("按 Ctrl+C 停止")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
        server.shutdown()


if __name__ == "__main__":
    main()
