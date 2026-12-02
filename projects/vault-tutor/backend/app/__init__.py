"""Vault 助教后端。

模块分工（读代码请按这个顺序）：
    corpus.py  读 vault → 切块          （数据接入）
    index.py   切块 → 倒排索引 → BM25   （检索）
    llm.py     检索引擎 + 问题 → 回答    （生成）
    server.py  回答 → HTTP JSON         （接口）

一条请求的完整路径：
    POST /api/ask
      → server._ask
      → App.ask
      → BM25Index.search      ← 找
      → LLMProvider.generate  ← 说
      → Answer.to_dict        ← 序列化
"""
