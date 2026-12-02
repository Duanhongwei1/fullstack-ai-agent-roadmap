"""llm.py —— 回答生成层。检索负责"找"，这里负责"说"。

对应课程：
    01-W04 面向对象      → LLMProvider 是抽象基类，多态换实现
    01-W05 装饰器与上下文 → 计时用 contextmanager（见 timed()）
    01-W08 类型系统      → dataclass + 类型标注 + Protocol 的思想
    05-W06 限流缓存日志  → 失败降级、超时、日志
    07-W01 LLM 全景与 API → 真实 API 怎么调（零依赖，用 urllib）
    07-W02 Prompt 进阶   → build_prompt 里的 six 原则
    07-W03 Function Calling → 这里的 tools 定义格式就是同一套 schema
    08-W02 手写 Agent    → Provider 抽象 + 降级，是 agent 的最小内核

核心设计：**检索和生成必须解耦**。
    检索能测（有召回率）、生成能换（有成本），两者混在一起就都没法优化。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass

from corpus import Chunk

# 分数低于这个值视为"没找到"。BM25 分数没有绝对意义，这个阈值
# 是对着本 vault 调出来的 —— 这就是"评测集"存在的意义（07-W05）。
MIN_SCORE = 3.0


@dataclass(frozen=True)
class Source:
    """一条引用。前端点它要能跳到原文那一行。"""

    doc: str
    heading: str
    start_line: int
    score: float
    snippet: str

    def to_dict(self) -> dict:
        return {
            "doc": self.doc,
            "heading": self.heading,
            "line": self.start_line,
            "score": round(self.score, 2),
            "snippet": self.snippet,
        }


@dataclass(frozen=True)
class Answer:
    text: str
    sources: tuple[Source, ...]
    provider: str
    latency_ms: int

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "sources": [s.to_dict() for s in self.sources],
            "provider": self.provider,
            "latency_ms": self.latency_ms,
        }


@contextmanager
def timed():
    """计时上下文管理器。W05 讲的 @contextmanager 就该用在这种地方。

    t = {}
    with timed() as box: ...
    box["ms"]
    """
    box: dict[str, int] = {}
    start = time.perf_counter()
    try:
        yield box
    finally:
        box["ms"] = int((time.perf_counter() - start) * 1000)


# ---------------------------------------------------------------- 句子抽取

_SENT_SPLIT = re.compile(r"(?<=[。！？!?\n])")


def pick_sentences(text: str, query: str, limit: int = 3, width: int = 220) -> str:
    """从一块里挑出和问题最相关的几句，拼成摘要。

    这叫 extractive（抽取式）：不改一个字，只选择。
    生成式的 LLM 是 abstractive（改写式）。先有抽取式的基线，
    你才能判断 LLM 到底"加值"了还是"加戏"了。
    """
    q = set(re.findall(r"[\u4e00-\u9fff]{2}|[a-zA-Z0-9_]+", query.lower()))
    sents = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
    if not sents:
        return text[:width]

    scored = []
    for i, s in enumerate(sents):
        low = s.lower()
        hit = sum(1 for t in q if t in low)
        if hit:
            scored.append((hit, -i, s))     # -i 让同分时靠前的优先
    scored.sort(reverse=True)

    chosen = sorted(((-neg_i), s) for _, neg_i, s in scored[:limit])
    out = " ".join(s for _, s in chosen) or sents[0]
    return out[:width] + ("…" if len(out) > width else "")


def to_sources(hits: list[tuple[Chunk, float]], query: str) -> tuple[Source, ...]:
    return tuple(
        Source(
            doc=c.doc,
            heading=c.heading or c.doc.rsplit("/", 1)[-1].removesuffix(".md"),
            start_line=c.start_line,
            score=s,
            snippet=pick_sentences(c.text, query),
        )
        for c, s in hits
    )


# ---------------------------------------------------------------- Provider

class LLMProvider(ABC):
    """所有回答生成器的契约。

    新增一个实现（OpenAI / 本地 Ollama / DeepSeek）只要实现 generate()，
    上层代码一行都不用改 —— 这就是 01-W04 讲的多态，
    也是 agent-lab 里 `LLMProvider` 的同一个思路。
    """

    name: str = "abstract"

    @abstractmethod
    def generate(self, question: str, hits: list[tuple[Chunk, float]]) -> Answer:
        ...


class ExtractiveProvider(LLMProvider):
    """零依赖的本地回答器：不调模型，直接把最相关的原文摘出来。

    它不是"假货"，是**基线**。任何 RAG 系统都该先跑通抽取式，
    再看 LLM 版本比它好多少。也正因为它是确定的，
    你才能拿它做单元测试（没有 API key 也能 CI）。
    """

    name = "extractive"

    def generate(self, question: str, hits: list[tuple[Chunk, float]]) -> Answer:
        # 注意：`box["ms"]` 必须在 with 块**结束之后**才能读。
        # timed() 的 finally 才写入这个键 —— 在块内 return 会 KeyError。
        # 这不是笔误，是 @contextmanager 的语义：退出时才执行清理。
        with timed() as box:
            sources, text = self._compose(question, hits)
        return Answer(text, sources, self.name, box["ms"])

    def _compose(
        self, question: str, hits: list[tuple[Chunk, float]]
    ) -> tuple[tuple[Source, ...], str]:
        sources = to_sources(hits, question)

        if not hits or hits[0][1] < MIN_SCORE:
            return (), (
                "这份 vault 里没有找到相关内容。\n"
                "换个说法试试，或者先把对应章节补上 ——"
                "笔记里没写的东西，我不编。"
            )

        lines = [f"在这份 vault 里找到 {len(sources)} 处相关内容：\n"]
        for i, s in enumerate(sources, 1):
            lines.append(f"**{i}. {s.heading}**（第 {s.start_line} 行，相关度 {s.score:.1f}）")
            lines.append(f"> {s.snippet}")
            lines.append("")

        lines.append(
            "_当前是本地抽取式回答：只摘原文，不改写。"
            "配置 ANTHROPIC_API_KEY 后，同样的检索结果会交给模型组织成自然语言。_"
        )
        return sources, "\n".join(lines)


SYSTEM_PROMPT = """你是一个学习路线图的助教。你的知识**只来自**下面提供的笔记片段。

规则：
1. 优先用笔记里的原话，不要自己发挥。
2. 每个结论后面标注来源，格式 `[文件名:行号]`。
3. 笔记里没有的内容，直接说"笔记里没有写这个"，不要补常识。
4. 如果问题涉及具体代码，把代码片段原样给出，不要重写。
5. 回答控制在 300 字以内，超出的部分用户不会看。"""


class AnthropicProvider(LLMProvider):
    """真实 LLM。零依赖：直接用 urllib 打 HTTP，不需要装 SDK。

    为什么要手写 HTTP：装 SDK 你就永远不知道请求长什么样。
    07-W01 讲 API，第一节就该是"用 curl 打一次"。
    """

    name = "anthropic"

    def __init__(self, api_key: str, model: str = "claude-3-5-haiku-latest"):
        self.api_key = api_key
        self.model = model

    def _build_user_prompt(self, question: str, hits: list[tuple[Chunk, float]]) -> str:
        parts = ["<notes>"]
        for c, s in hits:
            parts.append(
                f"<note file=\"{c.doc}\" line=\"{c.start_line}\" heading=\"{c.heading}\">\n"
                f"{c.text[:2500]}\n"
                f"</note>"
            )
        parts.append("</notes>")
        parts.append(f"\n<question>{question}</question>")
        return "\n".join(parts)

    def generate(self, question: str, hits: list[tuple[Chunk, float]]) -> Answer:
        sources = to_sources(hits, question)
        with timed() as box:
            text = self._post(question, hits)
        return Answer(text, sources, self.name, box["ms"])

    def _post(self, question: str, hits: list[tuple[Chunk, float]]) -> str:
        body = json.dumps({
            "model": self.model,
            "max_tokens": 1024,
            "system": SYSTEM_PROMPT,
            "messages": [{
                "role": "user",
                "content": self._build_user_prompt(question, hits),
            }],
        }).encode()

        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=body,
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
        return "".join(b.get("text", "") for b in data.get("content", [])).strip()


class FallbackProvider(LLMProvider):
    """降级包装器：真 provider 挂了就退回本地。

    线上最怕的不是回答得不好，是**整个服务挂掉**。
    05-W06 讲"限流缓存日志"，第一条其实是"降级"。
    """

    def __init__(self, primary: LLMProvider, backup: LLMProvider):
        self.primary = primary
        self.backup = backup
        self.name = f"{primary.name}→{backup.name}"

    def generate(self, question: str, hits: list[tuple[Chunk, float]]) -> Answer:
        try:
            return self.primary.generate(question, hits)
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as exc:
            ans = self.backup.generate(question, hits)
            note = f"\n\n_（真实模型调用失败，已降级到本地：{type(exc).__name__}）_"
            return Answer(ans.text + note, ans.sources, self.name, ans.latency_ms)


def get_provider() -> LLMProvider:
    """工厂函数。环境变量决定用哪个实现。

    这就是"配置驱动"：代码不改，部署时换环境变量。
    """
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    local = ExtractiveProvider()
    if not key:
        return local
    remote = AnthropicProvider(key, os.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"))
    return FallbackProvider(remote, local)
