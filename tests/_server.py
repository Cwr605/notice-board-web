"""测试用的临时服务：起一个独立端口的实例，用临时数据库，跑完自动清理。"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 控制台编码兜底：Windows 默认 GBK，打印中文/符号可能炸
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self):
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.tmp = tempfile.mkdtemp(prefix="notice-test-")
        self.db = os.path.join(self.tmp, "test.db")
        self.proc = None

    def __enter__(self):
        env = dict(os.environ, NOTICE_DB=self.db)
        self.proc = subprocess.Popen(
            [sys.executable, "app.py", "--port", str(self.port)],
            cwd=ROOT, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        for _ in range(80):
            try:
                with urllib.request.urlopen(self.base + "/api/meta", timeout=1) as r:
                    if r.status == 200:
                        return self
            except Exception:
                time.sleep(0.15)
        err = self.proc.stderr.read().decode(errors="replace") if self.proc else ""
        raise RuntimeError("服务启动失败：\n" + err)

    def __exit__(self, *exc):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()
        return False

    def request(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json; charset=utf-8")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                text = r.read().decode(errors="replace")
                try:
                    return r.status, json.loads(text)
                except json.JSONDecodeError:
                    return r.status, {"_raw": text}
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                return e.code, json.loads(body)
            except Exception:
                return e.code, {"raw": body}


class Checker:
    def __init__(self, title):
        self.title = title
        self.passed = 0
        self.failed = 0

    def check(self, name, condition, detail=""):
        if condition:
            self.passed += 1
            print(f"  PASS  {name}")
        else:
            self.failed += 1
            print(f"  FAIL  {name}  {detail}")

    def summary(self):
        total = self.passed + self.failed
        print(f"\n{self.title}: {self.passed}/{total} 通过")
        if self.failed:
            print(f"有 {self.failed} 项失败")
            return 1
        print("全部通过")
        return 0
