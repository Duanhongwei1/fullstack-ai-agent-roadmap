# agent-lab

> 一个**纯标准库、零第三方依赖**手写的迷你 Agent 运行时。
> 学习项目，对应路线图 `01-Python-从零到源码/W04-面向对象`。

---

## 为什么有这个项目

W04 讲的是"类、继承、多态、魔术方法"，但对着 `Pet` / `Circle` 写练习，你学不到它们**为什么存在**。

所以这里换个方向：**先写一个真的能跑的东西，让 OOP 的每个点都变成刚需。**

项目最终形态是一个迷你 Agent 运行时：能收消息、能选模型、能调工具、能记录轨迹。
现在它很小，但它会长大 —— 后面 W05 装饰器、W06 生成器、W07 异步、W08 Pydantic、
05 章 FastAPI、06 章持久化，全都能直接叠在这个项目上，而不是每学一章换一个玩具。

**一句话定位**：它是你路线图 08 章 W12「写 mini-agent-sdk」的提前版，
但现在只练 OOP，一个知识点都不掺别的。

---

## 学习地图

| Stage | 你会写什么 | 对应的 W04 知识点 | 状态 |
|---|---|---|---|
| **1. 数据模型** | `Message` / `Conversation` / `Role` | `@dataclass(frozen=True)`、`Enum`、魔术方法、`@property` | ✅ 代码已给，你来做实验 |
| **2. Provider 体系** | `LLMProvider` 抽象基类 + 2 个实现 + 工厂 | 继承、`super()`、`ABC`、多态、`@classmethod`、`@staticmethod` | ⏳ 待开工 |
| **3. 工具系统** | `Tool` 抽象 + 注册表 + `__call__` | 继承、注册表模式、`__call__`、类属性 | ⏳ |
| **4. Agent 主循环** | `Agent` 把前三个拼起来 | 组合优于继承、状态管理、`@property` | ⏳ |
| **5. 可观测性** | `TimedMixin` / `LoggingMixin` | 多继承、MRO、`super()` 协作 | ⏳ |

每个 Stage 结束你会拿到：能跑通的代码 + 一组测试 + 一组"改一行看现象"的实验。
**测试就是规格**，跑绿了才算做完。

---

## 目录结构

```
projects/agent-lab/
├── README.md              ← 你正在看的
├── TASKS.md               ← 当前 Stage 的任务清单（每关更新）
├── demo.py                ← 能直接跑，看到数据模型的实际行为
├── agentlab/
│   ├── __init__.py
│   └── messages.py        ← Stage 1：带密集注释的范本代码
└── tests/
    └── test_messages.py   ← Stage 1 验收测试（29 个用例）
```

---

## 怎么跑

```bash
cd projects/agent-lab

# 看演示（不需要装任何东西）
python3 demo.py

# 跑测试
python3 -m unittest discover -s tests -t . -v
```

> Python 3.10+ 即可。仓库里的 `.venv` 是 3.12，两者都验证过。

---

## 三条设计原则

这三个原则会贯穿整个项目，也是能直接搬到工作的东西：

**1. 边界用校验，内部用信任**
`Message` 在构造时就把 `"user"` 规范成 `Role.USER`，之后全链路都不用再判断类型。
校验只做一次，放在入口。

**2. 派生数据不存字段**
`total_chars`、`estimated_tokens` 都是现算的。存了就会有"改 A 忘改 B"的 bug。

**3. 对象对外部格式的转换集中在一个方法**
`to_payload()` 是唯一出口。哪天 API 格式变了（比如 Anthropic 的 `system` 字段单独传），只改这一个方法。

---

## 学完这个项目你应该能回答

- 为什么 `Role` 要写成 `class Role(str, Enum)`，不加 `str` 会怎样？
- `@dataclass(frozen=True)` 的 `frozen` 到底冻结了什么？为什么它让对象能进 `set`？
- `conv[:2]` 为什么返回 `Conversation` 而不是 `list`？
- `len(msg)` 返回字符数是谁规定的？不写 `__len__` 会怎样？
- 为什么 `total_chars` 要用 `@property` 而不是普通方法或字段？
- Stage 2 的 `LLMProvider` 如果是函数而不是类，会丢掉什么能力？
