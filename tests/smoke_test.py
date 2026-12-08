"""冒烟测试：证明核心链路还能跑，主路径与异常路径各覆盖一遍。

用法：
    python tests/smoke_test.py

期望输出全部 PASS，退出码 0。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _server import Server, Checker  # noqa: E402


def main():
    c = Checker("冒烟测试")
    with Server() as s:
        # ---------- 主路径 ----------
        status, body = s.request("GET", "/")
        c.check("主页返回 200", status == 200, str(status))

        status, body = s.request("GET", "/api/notices")
        c.check("列表接口 200", status == 200, str(status))
        c.check("示例数据已就绪（3 条）", body.get("total") == 3, str(body.get("total")))

        items = body.get("items", [])
        c.check("置顶排在最前", items and items[0].get("pinned") is True)

        status, body = s.request("GET", "/api/notices?category=%E6%95%99%E5%8A%A1")
        ok = status == 200 and body.get("items") and all(
            i["category"] == "教务" for i in body["items"])
        c.check("分类筛选只返回该分类", ok, str(body)[:120])

        # 新建
        status, created = s.request("POST", "/api/notices", {
            "title": "冒烟测试公告", "content": "由 smoke_test 创建", "category": "活动"
        })
        c.check("新建返回 201", status == 201, str(status))
        nid = created.get("id")
        c.check("新建返回 id", isinstance(nid, int) and nid > 0, str(nid))

        # 部分更新（置顶）
        status, updated = s.request("PUT", f"/api/notices/{nid}", {"pinned": True})
        c.check("置顶成功", status == 200 and updated.get("pinned") is True, str(status))

        status, body = s.request("GET", "/api/notices")
        c.check("列表总数 +1", body.get("total") == 4, str(body.get("total")))
        c.check("新建的置顶后排最前", body["items"][0].get("id") == nid)

        # 删除
        status, body = s.request("DELETE", f"/api/notices/{nid}")
        c.check("删除成功", status == 200 and body.get("deleted") == nid, str(status))
        status, _ = s.request("GET", f"/api/notices/{nid}")
        c.check("删除后再查返回 404", status == 404, str(status))

        # ---------- 异常路径 ----------
        status, body = s.request("POST", "/api/notices", {"title": "  ", "content": "x"})
        c.check("空标题被拦截（400 TITLE_REQUIRED）",
                status == 400 and body.get("error", {}).get("code") == "TITLE_REQUIRED",
                str(body))

        status, body = s.request("POST", "/api/notices", {"title": "x"})
        c.check("空正文被拦截（400 CONTENT_REQUIRED）",
                status == 400 and body.get("error", {}).get("code") == "CONTENT_REQUIRED",
                str(body))

        status, body = s.request("POST", "/api/notices",
                                 {"title": "x", "content": "y", "category": "不存在的分类"})
        c.check("非法分类被拦截（400 CATEGORY_INVALID）",
                status == 400 and body.get("error", {}).get("code") == "CATEGORY_INVALID",
                str(body))

        status, body = s.request("GET", "/api/notices?category=%E4%B9%B1%E5%86%99")
        c.check("查询参数非法分类被后端拦截（400）",
                status == 400 and body.get("error", {}).get("code") == "CATEGORY_INVALID",
                str(body))

        status, body = s.request("GET", "/api/notices?sort=abc")
        c.check("非法排序参数被拦截（400 SORT_INVALID）",
                status == 400 and body.get("error", {}).get("code") == "SORT_INVALID",
                str(body))

        status, body = s.request("GET", "/api/notices/999999")
        c.check("查不存在的公告返回 404",
                status == 404 and body.get("error", {}).get("code") == "NOTICE_NOT_FOUND",
                str(body))

        status, body = s.request("GET", "/..%2Fapp.py")
        c.check("路径越界被拒绝（非 200）", status in (400, 404), str(status))

        status, body = s.request("GET", "/api/stats")
        c.check("统计接口 200 且字段齐全",
                status == 200 and {"total", "pinned", "last7days", "byCategory"} <= set(body),
                str(body))

    return c.summary()


if __name__ == "__main__":
    sys.exit(main())
