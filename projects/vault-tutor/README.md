# Vault 助教

> 把你的 96 篇学习笔记，变成一个能对话、能引用的助教。
> 这是整个 `fullstack-ai-agent-roadmap` 的**实战主线**：每一章学的东西，最后都落在同一个产品上。

---

## 现在能跑什么（Stage 0，已完成）

零依赖、纯标准库，从 HTTP 服务到前端一行库都不用装：

```bash
cd projects/vault-tutor
python3 backend/run.py
# 打开 http://127.0.0.1:8000
```

输入「装饰器怎么写」，你会得到：

- 一个**带引用的回答**（引用精确到文件 + 行号）
- 右侧每一条引用可以点开看原文
- 换 `--vault ~/your-notes` 就能指向任何 Obsidian vault

验证全套功能：

```bash
python3 backend/app/smoke.py --port 8000
# [PASS] GET /api/health  200 chunks=1479 terms=35080
# [PASS] POST /api/ask 命中  200 sources=5
# [PASS] 路径穿越 → 403/404
# ...
# ✓ 全部通过
```

配一把 Anthropic key，同一个检索结果会交给真模型组织语言：

```bash
ANTHROPIC_API_KEY=sk-ant-... python3 backend/run.py
```

没 key 也能跑 —— 降级到本地抽取式回答。这不是"假货"，是**基线**：
先有确定性基线，你才判断得出 LLM 到底加值了还是加戏了。

---

## 一条请求的完整路径

```
浏览器 (frontend/app.js)
  │  POST /api/ask  {"question": "装饰器怎么写"}
  ▼
server.py         手写路由表 → 状态码 → JSON            ← 05-W01 HTTP 与 REST
  ▼
App.ask()         装配依赖，编排流程                    ← 01-W04 面向对象
  ▼
index.py          BM25 倒排索引 → Top-5 命中            ← 06-W05 全文检索 / 07-W04 RAG
  ▼
llm.py            Provider.generate → 回答 + 引用        ← 07-W01 LLM API / 01-W04 多态
  ▼
frontend/app.js   textContent 渲染（永不 innerHTML）     ← 02-W06 DOM / 安全
```

每一层各自能测、能换。这是整个项目唯一的架构原则：
**检索和生成解耦，数据和展示解耦。**

---

## 五个 Stage：每一章的落点

| Stage | 对应章节 | 交付什么 | 状态 |
|---|---|---|---|
| **0 · 打通** | 01 W01-W06、02 W01-W07、03 W01-W03、05 W01、06 W05、07 W01/W04 | 零依赖 RAG + 手写 HTTP + 原生前端 | ✅ 已完成 |
| **1 · 类型与测试** | 01 W08、05 W07、06 W04 | Pydantic 模型、pytest、评测集与 Recall@5 | ⏳ |
| **2 · 换框架** | 05 W02/W05、02 W08/W09、04 W01-W03 | FastAPI 重写、React + TS 重写前端、Hono 对照 | ⏳ |
| **3 · 有状态** | 05 W03、06 W01-W03、04 W04/W05/W06 | 登录鉴权、SQLite→PG、Redis 缓存、Next.js 路由 | ⏳ |
| **4 · 变成 Agent** | 07 W03/W05、08 W02-W07/W09/W10、05 W04 | 工具调用、Agent 循环、SSE 流式、trace、MCP | ⏳ |
| **5 · 上线** | 01 W09、05 W08、06 W06、09 全章 | 打包发布、Docker、监控、产品化 | ⏳ |

**完整的「课程文件 → 代码位置」对照表在 [docs/01-知识地图.md](docs/01-知识地图.md)。**
想知道"我学的这个到底用在哪"，查那张表。

---

## 目录

```
projects/vault-tutor/
├── README.md                  ← 你在这里
├── TASKS.md                   ← Stage 0 的动手实验
├── docs/
│   ├── 01-知识地图.md         ← ⭐ 96 个课程文件 ↔ 代码落点
│   └── 02-设计决策.md          ← 为什么这么选（每个选择都有代价）
├── backend/
│   ├── run.py                 ← 启动入口
│   └── app/
│       ├── corpus.py          ← 读 vault → 切块
│       ├── index.py           ← 切块 → 倒排索引 → BM25
│       ├── llm.py             ← 检索结果 → 回答（Provider 多态）
│       ├── server.py          ← 回答 → HTTP JSON（手写路由）
│       └── smoke.py           ← 端到端冒烟测试
└── frontend/
    ├── index.html             ← 语义标签 + a11y
    ├── style.css              ← Grid/Flex + 变量体系 + 动效
    └── app.js                 ← 原生 JS，零依赖，无框架
```

代码总量约 1200 行，注释比代码长 —— 注释里标着每个设计对应哪一周的课。

---

## 为什么不用现成框架起手

这不是"为了难而难"，是三个具体理由：

**1. 你迟早要知道框架替你做了什么。**
`server.py` 里手写的路由表，就是 FastAPI 装饰器背后那个 `dict`。
`_read_json()` 里那三行 Content-Length 校验，就是 FastAPI 的 `Body` 帮你做的。
不手写一遍，你会一直以为 `@app.post` 是魔法。

**2. 零依赖 = 你现在就能跑。**
装包要网络、要版本、要踩 wheel 坑。这个项目 `git clone` 完就能跑，
学习摩擦降到零 —— 你才有余力去思考"为什么"，而不是"为什么装不上"。

**3. 框架会变，HTTP 不会。**
FastAPI 会出 v1，React 会出 v20，HTTP 语义二十年没变。
底层跑通一遍，上面换什么框架都是"认路"不是"从零"。

Stage 2 会把 `server.py` 换成 FastAPI、把前端换成 React。
**那时候你感受到的"省了多少行"，才是这一章真正的收获。**

---

## 和 `projects/agent-lab/` 的关系

| | agent-lab | vault-tutor |
|---|---|---|
| 定位 | **零件车间**：某个知识点的最小实验 | **整机装配**：所有零件装成一个产品 |
| 范围 | 01 章 W01-W08 的机制验证 | 00-09 全章 |
| 产出 | `Message`/`Conversation` + 29 个单元测试 | 可运行的全栈应用 |
| 关系 | vault-tutor 的 Stage 4 会直接复用 agent-lab 的 `Conversation` | 它是主线的最终形态 |

一句话：**agent-lab 练手，vault-tutor 交货。**

---

## 现在该做什么

打开 [TASKS.md](TASKS.md)，做 Stage 0 的四个实验。
每个实验都是「改一处 → 跑一次 → 看结果变了什么」，不做完不进入 Stage 1。
