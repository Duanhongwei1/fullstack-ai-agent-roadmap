"""smoke.py —— 端到端冒烟测试（不依赖 pytest，直接跑）。

对应课程：
    05-W07 测试       → 冒烟测试是测试金字塔的顶层：只验"通不通"
    01-W03 函数与模块 → 被测对象是一个**跑起来的服务**，不是函数

用法（服务得先起来）：
    python3 backend/app/smoke.py --port 8848
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8848"


def call(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"content-type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def main() -> int:
    global BASE

    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8848)
    p.add_argument("--host", default="127.0.0.1")
    args = p.parse_args()
    BASE = f"http://{args.host}:{args.port}"

    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = ""):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
        if not ok:
            failures.append(name)

    # 1. 健康检查：索引建起来了
    status, health = call("GET", "/api/health")
    check("GET /api/health",
          status == 200 and health.get("chunks", 0) > 100,
          f"{status} chunks={health.get('chunks')} terms={health.get('terms')}")

    # 2. 正常提问：必须有答案 + 必须有引用
    status, ask = call("POST", "/api/ask", {"question": "装饰器怎么写"})
    hit_ok = status == 200 and bool(ask.get("text")) and bool(ask.get("sources"))
    check("POST /api/ask 命中", hit_ok,
          f"{status} {ask.get('latency_ms')}ms sources={len(ask.get('sources') or [])}")

    # 3. 检索质量：Top-1 应该落在装饰器那篇笔记里
    if hit_ok:
        top = ask["sources"][0]
        print(f"       top1: {top['heading']} @{top['doc']}:{top['line']} score={top['score']}")
        check("Top-1 落在 W05-装饰器", "W05-装饰器" in top["doc"], top["doc"])

    # 4. 空问题必须 400，不能 500
    status, err = call("POST", "/api/ask", {"question": "   "})
    check("空问题 → 400", status == 400, f"{status} {err.get('error')}")

    # 5. 路径穿越必须被拒
    status, err = call("GET", "/api/doc?path=../../../etc/passwd&line=1")
    check("路径穿越 → 403/404", status in (403, 404), f"{status} {err.get('error')}")
    check("没有泄漏 passwd", "root:" not in json.dumps(err, ensure_ascii=False))

    # 6. 正常读原文
    doc_path = urllib.parse.quote("01-Python-从零到源码/W04-面向对象.md")
    status, doc = call("GET", f"/api/doc?path={doc_path}&line=10")
    check("GET /api/doc 读取", status == 200 and len(doc.get("lines") or []) > 0,
          f"{status} {len(doc.get('lines') or [])} 行")

    # 7. 静态首页
    req = urllib.request.Request(BASE + "/")
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode()
    check("GET / 返回前端", resp.status == 200 and "Vault 助教" in html, f"{resp.status}")

    print()
    if failures:
        print(f"✗ {len(failures)} 项失败: {', '.join(failures)}")
        return 1
    print("✓ 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
