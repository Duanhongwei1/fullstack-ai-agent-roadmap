"""server.py —— 手写 HTTP 服务，零依赖。

对应课程：
    05-W01 HTTP 与 REST      → 请求行/请求头/请求体、状态码、Content-Type
    05-W02 FastAPI 入门      → 这里手写完，你才知道 FastAPI 替你做了什么
    05-W04 WebSocket 与 SSE  → Stage 4 会把 /api/ask 改成流式
    05-W06 限流缓存日志      → 每个请求打印耗时；Stage 3 加限流
    06-W03 Redis 全集        → 索引常驻内存 = 最原始的缓存

为什么不用 FastAPI 起手：
    07 章讲 API 的第一句是"先用 curl 打一次"。
    你自己写一遍 socket → 路由 → 序列化，再换框架，
    就知道 `@app.get` 到底省了你哪三十行。

跑：
    python3 backend/run.py --port 8000
"""

from __future__ import annotations

import json
import mimetypes
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from corpus import load_all
from index import build_index
from llm import LLMProvider, get_provider

# server.py 在 projects/vault-tutor/backend/app/ 下，按层往上数：
#   parents[0]=app  [1]=backend  [2]=vault-tutor  [3]=projects  [4]=仓库根
HERE = Path(__file__).resolve()
PROJECT = HERE.parents[2]          # projects/vault-tutor
FRONTEND = PROJECT / "frontend"
REPO = HERE.parents[4]             # 仓库根
DEFAULT_VAULT = REPO / "全栈学习路线"


class App:
    """应用状态。所有依赖都在这里显式装配，不用全局变量。

    这叫依赖注入的朴素版：谁需要 index，谁从 app 拿，
    测试时换成假对象就行。
    """

    def __init__(self, vault: Path, llm: LLMProvider | None = None):
        self.vault = vault
        self.chunks = load_all(vault)
        self.index = build_index(tuple(self.chunks))
        self.llm = llm or get_provider()

    def ask(self, question: str, top_k: int = 5) -> dict:
        hits = self.index.search(question, top_k=top_k)
        answer = self.llm.generate(question, hits)
        return answer.to_dict()

    def read_doc(self, doc: str, line: int = 1, span: int = 40) -> dict:
        """按引用打开原文。前端「点击跳转」就靠这个接口。

        安全要点：doc 必须是 vault 内的相对路径。
        这就是 05-W03 讲的越权漏洞最朴素的一种 ——
        一个 `../` 就能读到系统任意文件。
        """
        target = (self.vault / doc).resolve()
        if not str(target).startswith(str(self.vault.resolve())):
            raise PermissionError("路径越界")
        if not target.is_file():
            raise FileNotFoundError(doc)

        lines = target.read_text(encoding="utf-8").splitlines()
        start = max(1, min(line, len(lines)))
        end = min(len(lines), start + span)
        return {
            "doc": doc,
            "line": start,
            "lines": [
                {"n": i, "text": lines[i - 1]}
                for i in range(start, end + 1)
            ],
        }


class Router:
    """极简路由表：(method, path) → handler。

    FastAPI 的装饰器在干的事，就是往这样一个 dict 里塞引用。
    """

    def __init__(self):
        self._table: dict[tuple[str, str], callable] = {}

    def route(self, method: str, path: str):
        def deco(fn):
            self._table[(method, path)] = fn
            return fn
        return deco

    def match(self, method: str, path: str):
        return self._table.get((method, path))


def make_handler(app: App, router: Router):
    class Handler(BaseHTTPRequestHandler):
        server_version = "VaultTutor/0.1"

        # ---- 基础设施 ----
        def _send(self, status: int, body: bytes, ctype: str):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj: dict):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self._send(status, body, "application/json; charset=utf-8")

        def _read_json(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 1_000_000:       # 挡掉超大请求体
                raise ValueError("请求体为空或过大")
            return json.loads(self.rfile.read(n) or b"{}")

        def log_message(self, fmt, *args):
            # 默认日志太吵，只要方法 + 路径 + 耗时
            sys.stderr.write(f"[{self.log_date_time_string()}] {self.command} {self.path}\n")

        # ---- 分发 ----
        def _dispatch(self, method: str):
            t0 = time.perf_counter()
            path = urlparse(self.path).path
            try:
                fn = router.match(method, path)
                if fn:
                    status, payload, ctype = fn(self)
                    self._send(status, payload, ctype)
                elif method == "GET":
                    self._serve_static(path)
                else:
                    self._json(404, {"error": "no route"})
            except PermissionError as exc:
                self._json(403, {"error": str(exc)})
            except FileNotFoundError as exc:
                self._json(404, {"error": f"not found: {exc}"})
            except (ValueError, json.JSONDecodeError) as exc:
                self._json(400, {"error": str(exc)})
            except Exception:
                traceback.print_exc()
                self._json(500, {"error": "internal error"})
            finally:
                ms = (time.perf_counter() - t0) * 1000
                sys.stderr.write(f"  → {ms:.0f}ms\n")

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "content-type")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.end_headers()

        # ---- 静态文件 ----
        def _serve_static(self, path: str):
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (FRONTEND / name).resolve()
            if not str(target).startswith(str(FRONTEND.resolve())):
                return self._json(403, {"error": "路径越界"})
            if not target.is_file():
                return self._json(404, {"error": "not found"})
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype == "application/javascript":
                ctype += "; charset=utf-8"
            self._send(200, target.read_bytes(), ctype)

    return Handler


def build_app(vault: Path) -> tuple[App, Router]:
    app = App(vault)
    router = Router()

    @router.route("GET", "/api/health")
    def _health(h):
        stats = {**app.index.stats, "provider": app.llm.name, "vault": app.vault.name}
        return 200, json.dumps(stats, ensure_ascii=False).encode(), "application/json; charset=utf-8"

    @router.route("POST", "/api/ask")
    def _ask(h):
        data = h._read_json()
        q = (data.get("question") or "").strip()
        if not q:
            raise ValueError("question 不能为空")
        k = int(data.get("top_k") or 5)
        result = app.ask(q, top_k=max(1, min(k, 10)))
        return 200, json.dumps(result, ensure_ascii=False).encode(), "application/json; charset=utf-8"

    @router.route("GET", "/api/doc")
    def _doc(h):
        qs = parse_qs(urlparse(h.path).query)
        doc = (qs.get("path") or [""])[0]
        line = int((qs.get("line") or ["1"])[0])
        result = app.read_doc(doc, line)
        return 200, json.dumps(result, ensure_ascii=False).encode(), "application/json; charset=utf-8"

    return app, router


def main(argv: list[str] | None = None):
    import argparse

    p = argparse.ArgumentParser(description="Vault 助教 —— 你的笔记问答服务")
    p.add_argument("--vault", type=Path, default=DEFAULT_VAULT, help="笔记根目录")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--host", default="127.0.0.1")
    args = p.parse_args(argv)

    vault = args.vault.expanduser().resolve()
    if not vault.is_dir():
        sys.exit(f"找不到笔记目录: {vault}")

    print(f"语料目录 : {vault}")
    print("正在建索引 …", end="", flush=True)
    t0 = time.perf_counter()
    app, router = build_app(vault)
    print(f"\r索引就绪 : {app.index.stats}  用时 {(time.perf_counter()-t0)*1000:.0f}ms")
    print(f"回答方式 : {app.llm.name}")
    print(f"打开     : http://{args.host}:{args.port}")
    print("按 Ctrl+C 停止\n")

    srv = ThreadingHTTPServer((args.host, args.port), make_handler(app, router))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
