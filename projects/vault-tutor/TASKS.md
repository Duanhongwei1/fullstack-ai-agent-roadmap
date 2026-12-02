# Stage 0 任务单

> 规则只有一条：**改一处 → 跑一次 → 说出变了什么**。
> 不要一次改三处，不要改完不看输出。

启动：

```bash
cd projects/vault-tutor
python3 backend/run.py          # 另开一个终端
python3 backend/app/smoke.py --port 8000
```

---

## A. 六个实验

### A1 · 把 `top_k` 改成 1

`backend/app/server.py` 的 `_ask()` 里：

```python
result = app.ask(q, top_k=max(1, min(k, 10)))   # 改 min(k, 10) → 1
```

**看什么**：回答只剩一条引用，右侧只剩一张卡片。

**要理解**：`top_k` 是**召回数量**，不是"答案里的点数"。
调大它，输入 token 涨、答案可能更全也可能更散。
这个旋钮的成本在哪 —— 算一下 5 块 vs 10 块的输入 token 差。

---

### A2 · 把 `MIN_SCORE` 提到 20，问一个笔记里没有的问题

`backend/app/llm.py` 第 30 行附近：

```python
MIN_SCORE = 3.0     # → 改成 20.0
```

然后问「怎么给猫剪指甲」。

**看什么**：回答变成"这份 vault 里没有找到相关内容"。

**要理解**：这是 **拒答阈值**。调低 → 硬凑答案（幻觉源头之一）；
调高 → 该答的也不答（召回损失）。这个数没有任何理论最优，
只能用评测集试出来 —— 这就是 Stage 1 非做不可的原因。

---

### A3 · 把中文字符二元切分改成单字

`backend/app/index.py` 的 `tokenize()`：

```python
run[i:i + 2] for i in range(len(run) - 1)     # → run[i:i + 1] for i in range(len(run))
```

**看什么**：索引词数从 35080 涨到十几万，建索引变慢，检索结果变散。

**要理解**：单字粒度 → 召回高但精度崩（"的""是"到处都是）；
bigram 是精度和召回的折中。这是搜索引擎分词策略的第一课。

改完记得改回去（`git checkout backend/app/index.py`）。

---

### A4 · 删掉路径校验，然后用 curl 打它

`backend/app/server.py` 的 `read_doc()`，注释掉这两行：

```python
# if not str(target).startswith(str(self.vault.resolve())):
#     raise PermissionError("路径越界")
```

重启服务后：

```bash
curl "http://127.0.0.1:8000/api/doc?path=../../../../etc/passwd&line=1"
```

**看什么**：`root:x:0:0:root:/root:/bin/bash` 直接吐出来。

**然后**：把校验加回去，`smoke.py` 的第 5 项会从 FAIL 变回 PASS。

**要理解**：路径穿越是 Web 最古老的漏洞之一（CWE-22），
一行 `startswith` 就能挡。但**用户可控的路径拼接**必须每次都想一遍。
这就是 05-W03 讲的"越权"的最小形态。

---

### A5 · 把 `textContent` 换成 `innerHTML`

`frontend/app.js` 的 `el()` 函数：

```js
if (text != null) node.textContent = text;   // → node.innerHTML = text;
```

然后故意往笔记里加一行：

```markdown
<img src=x onerror="alert('XSS')">
```

再问一个能命中这行的问题。

**看什么**：浏览器弹窗。

**要理解**：XSS 不需要复杂利用 —— 一个 `innerHTML` 和一个 `<img onerror>` 就够了。
这个项目**全程只用 `textContent`**，这不是洁癖，是唯一的正确做法。
参考 05-W03。

---

### A6 · 去掉 `frozen=True`

`backend/app/corpus.py` 的 `@dataclass(frozen=True)` → `@dataclass`

然后重启。

**看什么**：

```
TypeError: unhashable type: 'Chunk'
```

**要理解**：`build_index` 用 `@lru_cache`，它需要参数**可哈希**。
可变对象默认不可哈希 → 缓存直接崩。这就是 W04 讲的
"为什么 frozen dataclass 能当 dict key"的现场。

---

## B. 三道动手题

### B1 · 加一个只做检索的接口（20 行内）

```
GET /api/search?q=装饰器&k=5
→ {"query": "...", "hits": [{"doc","heading","line","score"}, ...]}
```

**不许**调用 `App.ask()`。只调 `self.index.search()`。

**为什么**：这题在逼你体会 **D6（检索与生成解耦）**。
做完你会发现：写检索接口只用了 5 行，而它已经是产品的一半。

**验收**：`curl "127.0.0.1:8000/api/search?q=BM25"` 能返回 5 条，且不含任何回答文本。

---

### B2 · 让 `top_k` 从请求里来（前端可调）

现在 `_ask()` 里写死了 `top_k=max(1, min(k, 10))`，但前端从不传。
给前端加一个 3/5/8 的切换按钮。

**考什么**：你得像 `_ask` 的作者想的那样——**服务端永远不能相信前端**。
`min(k, 10)` 那个夹逼就是这个意思。前端传 `k=9999` 会怎样？传 `k=-1` 呢？

---

### B3 · 建最小的评测集（这题最重要）

新建 `backend/app/eval_cases.py`：

```python
CASES = [
    {"q": "装饰器怎么写",      "expect": "W05-装饰器与上下文.md"},
    {"q": "MRO 是什么",        "expect": "W04-面向对象.md"},
    {"q": "JWT 怎么验证",      "expect": "W03-认证授权.md"},
    # …凑到 20 条
]
```

再写一个 `eval.py`，逐条跑 `index.search(q, top_k=5)`，
统计 **Recall@5**（期望文件出现在前 5 条里的比例）。

```bash
python3 backend/app/eval.py --port 0    # 不需要起服务，直接 import
```

**要理解**：有了这个数字，`MIN_SCORE`、`top_k`、bigram vs jieba
全都从"我觉得"变成"测出来"。

**基线**：现在的 BM25 应该能到 80% 以上。如果低于 70%，
先看是切片太碎（`corpus.py` 的 `CHUNK_CHARS`）还是分词问题。

---

## C. 做完之后

对着 `docs/01-知识地图.md`，找到你**刚动过的**那几个文件对应哪几周：

- A1/A2 → 07-W04 RAG、05-W06 参数
- A3 → 06-W05 全文检索
- A4 → 05-W03 认证授权（越权）
- A5 → 02-W06 DOM + 安全
- A6 → 01-W04 面向对象
- B3 → 07-W05 评测

如果你能不看表说出上面这六条对应关系，Stage 0 就算过了。
