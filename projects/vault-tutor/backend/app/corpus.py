"""corpus.py —— 把 Obsidian vault 变成可检索的语料库。

对应课程（文件头标注是为了让你学的时候能对得上号）：
    01-W01 语法基础      → dataclass / 类型标注 / f-string
    01-W02 数据结构      → list / dict / Counter
    01-W03 函数与模块    → 纯函数 + 模块拆分
    01-W04 面向对象      → Chunk 数据类（frozen + 派生属性）
    01-W06 迭代器与生成器 → yield 逐块产出，不把所有内容一次性读进内存

设计要点：切片是 RAG 的地基。切错了，后面检索再花哨也救不回来。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class Chunk:
    """一个可检索的最小单元。

    frozen=True 的理由和 agent-lab 里一样：切完就固定，
    后面索引、缓存、去重都靠它的 hash。
    """

    id: str                 # 稳定 ID：相对路径#序号
    doc: str                # 相对路径，如 "01-Python-从零到源码/W04-面向对象.md"
    heading: str            # 这一块属于哪个 ## 标题
    text: str               # 正文
    start_line: int         # 起始行号，前端点击引用要跳到这一行

    @property
    def chars(self) -> int:
        return len(self.text)

    @property
    def title(self) -> str:
        """给前端显示的短标题。"""
        name = self.doc.rsplit("/", 1)[-1].removesuffix(".md")
        return f"{name} › {self.heading}" if self.heading else name


# 只按二级标题切。三级标题太碎，一级标题（# 文档名）太粗。
_HEADING_RE = re.compile(r"^##\s+(?!#)(.+)$")


def split_markdown(doc: str, text: str) -> Iterator[Chunk]:
    """按 `## 标题` 把一份 Markdown 切成若干块。

    行号一定要记住 —— 前端「引用可点击跳转」的功能全靠它，
    这是 RAG 产品能不能被信任的分水岭。
    """
    heading = ""
    buf: list[str] = []
    start = 1
    seq = 0

    def flush(end_line: int, start_line: int, head: str, body: list[str]):
        nonlocal seq
        content = "\n".join(body).strip()
        if len(content) < 20:          # 丢掉空块和只有标题的块
            return None
        chunk = Chunk(
            id=f"{doc}#{seq}",
            doc=doc,
            heading=head,
            text=content,
            start_line=start_line,
        )
        seq += 1
        return chunk

    for lineno, line in enumerate(text.splitlines(), 1):
        m = _HEADING_RE.match(line)
        if m:
            chunk = flush(lineno, start, heading, buf)
            if chunk:
                yield chunk
            heading = m.group(1).strip()
            buf = [line]
            start = lineno
        else:
            buf.append(line)

    chunk = flush(len(buf), start, heading, buf)
    if chunk:
        yield chunk


def iter_chunks(root: Path) -> Iterator[Chunk]:
    """遍历整个 vault，产出所有块。

    注意这里是**生成器**：1000 篇笔记也不会一次性吃掉全部内存。
    换成 list 就退化成"先把整本书读进内存"。
    """
    for md in sorted(root.rglob("*.md")):
        # 跳过 Obsidian 配置和隐藏目录
        parts = md.relative_to(root).parts
        if any(p.startswith(".") for p in parts):
            continue
        try:
            text = md.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        yield from split_markdown(md.relative_to(root).as_posix(), text)


def load_all(root: Path) -> list[Chunk]:
    return list(iter_chunks(root))


if __name__ == "__main__":
    import sys

    base = Path(sys.argv[1] if len(sys.argv) > 1 else ".").expanduser().resolve()
    chunks = load_all(base)
    print(f"语料根目录: {base}")
    print(f"切出 {len(chunks)} 块，共 {sum(c.chars for c in chunks):,} 字符")
    for c in chunks[:5]:
        print(f"  [{c.start_line:>4}] {c.title}  ({c.chars} 字)")
