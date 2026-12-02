"""index.py —— 倒排索引 + BM25 打分（零依赖，纯 Python）。

对应课程：
    01-W02 数据结构     → Counter / defaultdict
    01-W03 函数与模块   → tokenize() 是纯函数，好测试
    01-W04 面向对象     → BM25Index 封装索引状态
    06-W05 向量数据库   → 先做关键词检索（BM25），后续 Stage 3 换向量
    07-W04 RAG 完整实现 → 「混合检索」的 BM25 那一半

为什么先做 BM25 而不是向量检索：
    1. 零依赖、无需下载模型，你立刻能跑
    2. 中文关键词命中率其实很高，先建立"检索质量"的直觉
    3. 后面加向量做混合检索时，你才知道向量到底补了什么
    4. 这是 Elasticsearch / Lucene 的同一套东西，不是玩具

真正的生产 RAG 是 BM25 + 向量 + reranker 三件套；这里先交付第一件。
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from functools import lru_cache

from corpus import Chunk

# 中文用二元切分（bigram），英文用词。
# 为什么不装 jieba：多一个依赖就多一个"为什么装不上"的坑。
# bigram 在中文检索里召回率够用，而且完全可解释 —— 你能手算每一分。
_EN_WORD = re.compile(r"[a-z0-9_+#]{2,}")
_ZH_RUN = re.compile(r"[\u4e00-\u9fff]+")

# 高频虚词没有区分度，直接丢掉（这叫 stopword 过滤）
STOP = {
    "什么", "怎么", "为什", "么是", "我们", "你们", "他们", "这个", "那个",
    "一个", "可以", "的是", "是不", "不是", "就是", "如果", "因为", "所以",
    "the", "and", "for", "with", "that", "this", "you", "are", "from",
}


def tokenize(text: str) -> list[str]:
    """把一段文本切成检索用的 token。

    中英混排的笔记必须两种规则各走一遍，否则中文查不到、英文也被切碎。
    """
    low = text.lower()
    tokens = [w for w in _EN_WORD.findall(low) if w not in STOP]
    for run in _ZH_RUN.findall(low):
        tokens.extend(
            run[i:i + 2] for i in range(len(run) - 1)
            if run[i:i + 2] not in STOP
        )
    return tokens


class BM25Index:
    """Okapi BM25。

    score(q, d) = Σ_{t∈q} IDF(t) · (tf · (k1+1)) / (tf + k1·(1 - b + b·|d|/avgdl))
    - k1 控制「词频饱和」：一个词出现 100 次不该比出现 10 次强 10 倍
    - b  控制「长度惩罚」：长文档天然容易命中，要压一压
    """

    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1 = k1
        self.b = b

        self._tf: list[Counter[str]] = []
        self._len: list[int] = []
        df: Counter[str] = Counter()

        for c in chunks:
            toks = tokenize(c.text)
            tf = Counter(toks)
            self._tf.append(tf)
            self._len.append(len(toks))
            df.update(tf.keys())          # 每块只算一次文档频次

        n = len(chunks) or 1
        self._avgdl = (sum(self._len) / n) or 1.0
        # IDF 用 log(1 + ...) 保证永远为正，避免"词越常见分越低"变负分
        self._idf: dict[str, float] = {
            t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()
        }

    def search(self, query: str, top_k: int = 5) -> list[tuple[Chunk, float]]:
        """返回 (块, 分数) 列表，按分数降序。

        query 里出现过的词，在索引里找不到时跳过 —— 不报错，
        因为用户随手打的词一半是索引里没有的。
        """
        q_tokens = tokenize(query)
        if not q_tokens:
            return []

        scores: dict[int, float] = defaultdict(float)
        for t in set(q_tokens):                 # 去重：同一词只加一次 IDF
            idf = self._idf.get(t)
            if idf is None:
                continue
            for i, tf in enumerate(self._tf):
                f = tf.get(t)
                if not f:
                    continue
                dl = self._len[i]
                denom = f + self.k1 * (1 - self.b + self.b * dl / self._avgdl)
                scores[i] += idf * f * (self.k1 + 1) / denom

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        return [(self.chunks[i], s) for i, s in ranked]

    @property
    def stats(self) -> dict[str, int]:
        return {
            "chunks": len(self.chunks),
            "terms": len(self._idf),
            "avg_len": round(self._avgdl),
        }


@lru_cache(maxsize=2)
def build_index(chunks: tuple[Chunk, ...]) -> BM25Index:
    """建索引只做一次。

    lru_cache 在这里是「进程内缓存」：服务起来后第一次请求慢，
    之后所有请求复用。这正是 06 章讲的缓存最原始形态 ——
    不用 Redis 也能先有缓存，只是它活不过重启。
    """
    return BM25Index(list(chunks))


if __name__ == "__main__":
    import sys
    from pathlib import Path

    from corpus import load_all

    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").expanduser().resolve()
    chunks = load_all(root)
    idx = build_index(tuple(chunks))
    print(f"索引统计: {idx.stats}")

    for q in ["装饰器怎么写", "BM25 和向量检索的区别", "JWT 鉴权", "MCP 协议"]:
        print(f"\n查询: {q}")
        for c, s in idx.search(q, top_k=3):
            print(f"  {s:6.3f}  [{c.start_line:>4}] {c.title}")
