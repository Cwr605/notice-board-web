"""契约测试：把「接口返回长什么样」钉死，字段名、类型、错误结构一旦变动就失败。

依据：docs/接口契约.md

用法：
    python tests/contract_test.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _server import Server, Checker  # noqa: E402

NOTICE_FIELDS = {
    "id": int,
    "title": str,
    "content": str,
    "category": str,
    "pinned": bool,
    "createdAt": str,
    "updatedAt": str,
}


def check_notice(c, obj, where=""):
    keys = set(obj)
    c.check(f"{where} 字段集合完全匹配契约", keys == set(NOTICE_FIELDS),
            f"多出={keys - set(NOTICE_FIELDS)} 缺少={set(NOTICE_FIELDS) - keys}")
    for name, typ in NOTICE_FIELDS.items():
        value = obj.get(name)
        if typ is bool:
            c.check(f"{where}.{name} 是布尔", isinstance(value, bool), repr(value))
        elif typ is int:
            c.check(f"{where}.{name} 是整数", isinstance(value, int) and not isinstance(value, bool),
                    repr(value))
        else:
            c.check(f"{where}.{name} 是字符串", isinstance(value, str), repr(value))
    c.check(f"{where}.category 在枚举内",
            obj.get("category") in ("教务", "活动", "社团", "事务", "其他"),
            str(obj.get("category")))
    c.check(f"{where}.createdAt 形如 YYYY-MM-DD HH:MM:SS",
            isinstance(obj.get("createdAt"), str) and len(obj["createdAt"]) == 19
            and obj["createdAt"][4] == "-" and obj["createdAt"][13] == ":",
            str(obj.get("createdAt")))


def check_error(c, status, body, expect_status, expect_code, where=""):
    c.check(f"{where} 状态码 {expect_status}", status == expect_status, str(status))
    c.check(f"{where} 结构是 {{error:{{code,message}}}}",
            isinstance(body.get("error"), dict)
            and set(body["error"]) >= {"code", "message"},
            str(body)[:160])
    c.check(f"{where} code = {expect_code}",
            body.get("error", {}).get("code") == expect_code,
            str(body)[:160])
    c.check(f"{where} message 非空",
            isinstance(body.get("error", {}).get("message"), str)
            and body["error"]["message"].strip() != "",
            str(body)[:160])


def main():
    c = Checker("契约测试")
    with Server() as s:
        # ---- 列表接口 ----
        status, body = s.request("GET", "/api/notices")
        c.check("列表 200", status == 200, str(status))
        c.check("列表结构含 items/total", {"items", "total"} <= set(body), str(body)[:120])
        c.check("items 是数组", isinstance(body.get("items"), list))
        c.check("total 与 items 长度一致", body.get("total") == len(body.get("items", [])),
                f"{body.get('total')} vs {len(body.get('items', []))}")
        check_notice(c, body["items"][0], "Notice[0]")

        # ---- 新建接口 ----
        status, created = s.request("POST", "/api/notices",
                                    {"title": "契约测试", "content": "内容",
                                     "category": "社团", "pinned": False})
        c.check("新建 201", status == 201, str(status))
        check_notice(c, created, "POST 返回")
        c.check("新建的 pinned 默认 false", created.get("pinned") is False)

        # ---- 详情接口 ----
        status, detail = s.request("GET", f"/api/notices/{created['id']}")
        c.check("详情 200", status == 200, str(status))
        check_notice(c, detail, "详情返回")

        # ---- 统计接口 ----
        status, stats = s.request("GET", "/api/stats")
        c.check("统计 200", status == 200, str(status))
        c.check("统计字段齐全", {"total", "pinned", "last7days", "byCategory"} <= set(stats),
                str(stats)[:120])
        c.check("统计 total 是整数", isinstance(stats.get("total"), int))
        c.check("统计 pinned 是整数", isinstance(stats.get("pinned"), int))
        c.check("统计 byCategory 是对象", isinstance(stats.get("byCategory"), dict))

        # ---- meta 接口 ----
        status, meta = s.request("GET", "/api/meta")
        c.check("meta 200", status == 200, str(status))
        c.check("meta.categories 是数组且非空",
                isinstance(meta.get("categories"), list) and len(meta["categories"]) == 5,
                str(meta)[:120])
        c.check("meta 带长度上限", {"maxTitle", "maxContent"} <= set(meta))

        # ---- 错误契约 ----
        status, body = s.request("POST", "/api/notices", {"title": "", "content": "x"})
        check_error(c, status, body, 400, "TITLE_REQUIRED", "空标题")

        status, body = s.request("GET", "/api/notices/999999")
        check_error(c, status, body, 404, "NOTICE_NOT_FOUND", "公告不存在")

        status, body = s.request("GET", "/api/not-exists")
        check_error(c, status, body, 404, "NOT_FOUND", "接口不存在")

        status, body = s.request("DELETE", f"/api/notices/{created['id']}")
        c.check("删除返回 {deleted: id}",
                status == 200 and body.get("deleted") == created["id"], str(body))

    return c.summary()


if __name__ == "__main__":
    sys.exit(main())
