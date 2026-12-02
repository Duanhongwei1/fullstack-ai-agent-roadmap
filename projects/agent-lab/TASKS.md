# 任务清单

> 规则：**每个实验都要亲手改、亲手跑、亲眼看报错。** 只看代码等于没学。
> 每次改完记得 `git diff` 看一眼，再 `git checkout` 改回来。

---

## Stage 1 · 数据模型（当前）

### 已经做好的

`agentlab/messages.py` 是给你读的范本，别跳过注释。跑一遍：

```bash
cd projects/agent-lab
python3 demo.py
python3 -m unittest discover -s tests -t . -v
```

看到 29 个测试全绿、demo 有输出，说明环境没问题。

---

### 实验 1：`frozen=True` 到底冻结了什么

**改**：`messages.py` 里 `Message` 的装饰器，把 `@dataclass(frozen=True)` 改成 `@dataclass`。

**跑**：`python3 -m unittest discover -s tests -t . -v`

**你会看到**：两条测试红。

1. `test_frozen_blocks_assignment` —— 赋值不再报错（对象能改了）
2. `test_equality_and_hash` —— `TypeError: unhashable type: 'Message'`

**为什么**：dataclass 生成 `__eq__` 时会顺手把 `__hash__` 设为 `None`。因为"可变 + 值相等"的对象一旦进 `set` 再被改，`set` 的内部结构就坏了。Python 选择直接禁止。

**一句话记住**：`frozen=True` 不是为了防你改，是为了让对象**可 hash**。

**改回来。**

---

### 实验 2：`!r` 会二次转义

**改**：`Message.__repr__` 最后一行，改回

```python
return f"<Message {who}{self.role.value} {snippet!r}>"
```

**跑**：`python3 -m unittest tests.test_messages.TestMessage.test_repr_handles_tool_name_and_newline -v`

**你会看到**：期望 `'第一行\n第二行'`，实际 `'第一行\\n第二行'`，多了一个反斜杠。

**为什么**：你先前已经 `replace("\n", "\\n")` 把真换行转成了**两个字面字符**（反斜杠 + n）。`!r` 又在这基础上再转义一次，反斜杠翻倍。

**一句话记住**：`!r` 是"给别人看的、可还原的表示"，手动拼接的字符串不要再套 `!r`。

**改回来。**

---

### 实验 3：切片为什么要返回同类型

**改**：`Conversation.__getitem__` 里，把 slice 分支改成

```python
return self._messages[index]        # 直接返回 list
```

**跑**：`python3 -m unittest tests.test_messages.TestConversation.test_getitem_index_and_slice -v`

**你会看到**：`AssertionError: <class 'list'> is not an instance of <class 'Conversation'>`

**为什么**：`list`、`str`、`tuple` 的切片都返回同类型，调用方才能写出 `conv[:2].to_payload()` 这种连续调用。返回 `list` 的话，调用方得多记一条"切片后能力降级"的规则。

**一句话记住**：**切片返回同类型对象**，是容器协议里的不成文约定。

**改回来。**

---

### 实验 4：删掉 `__len__` 会连锁崩掉什么

**改**：把 `Conversation.__len__` 整个方法注释掉。

**跑**：`python3 demo.py`

**你会看到**：

```
TypeError: object of type 'Conversation' has no len()
```

`demo.py` 里 `len(conv)`、`for i, m in enumerate(conv)` 前面的 `print(conv)`（因为 `__repr__` 里调了 `len(self)`）全都会炸。

**更值得看的一点**：`__len__` 还偷偷决定了**真值判断**。把 `__len__` 保留、但改成 `return 0`，然后跑：

```python
print(bool(Conversation().add("有消息")))   # False！
```

**为什么**：对象没有 `__bool__` 时，`bool(obj)` 会退回去看 `__len__`。返回 0 → 假。

**一句话记住**：魔术方法是**协议**，一个方法被删，一串内置语法跟着失效。

**改回来。**

---

### 实验 5：`Role` 不加 `str` 会怎样

**改**：`class Role(str, Enum)` 改成 `class Role(Enum)`。

**跑**：全套测试。

**你会看到**：至少两条红。

1. `json.dumps({"role": Role.USER})` → `TypeError: Object of type Role is not JSON serializable`
2. `Role.USER == "user"` → `False`（枚举成员和字符串不是一个东西）

注意：`f"{Role.USER}"` 依然输出 `user`，因为你保留了 `__str__`。这恰好说明**显式写 `__str__` 比依赖 `str` 混入更可控** —— 但 `json` 和 `==` 这两件事，`__str__` 帮不了你，只有继承 `str` 才行。

**为什么**：`str` 混入让枚举成员**同时是**一个字符串，`json` 模块按 `str` 处理它，`==` 走字符串比较。

**一句话记住**：`class X(str, Enum)` 是 Web 项目的标准写法，就为了这三条。

**改回来。**

---

### 实验 6：边界校验放在哪一层

**改**：`Conversation.add()` 里，把这两行删掉

```python
if not isinstance(msg, Message):
    raise TypeError(...)
```

**跑**：

```python
from agentlab.messages import Conversation
c = Conversation()
c.add(123)
print(c)          # 这里不炸
c.to_payload()    # 这里才炸
```

**你会看到**：`AttributeError: 'int' object has no attribute 'role'`，而且炸在**离出错点很远的地方**。

**为什么**：错误的输入会一路被携带，直到某个真正用它的人踩炸弹。这时候栈已经深了，你不知道是谁塞进来的 123。

**一句话记住**：**校验放在入口，一次就够。** 之后全链路都可以信任类型。这就是 `Message.__post_init__` 存在的理由。

**改回来。**

---

### 动手题 D1：给 `Conversation` 加 `trim_to_chars`

真实项目里上下文窗口有限，一定要裁剪对话。这一题考的是：**返回同类型 + 不改原对象 + 派生计算**。

**规格**（写进 `Conversation` 类）：

```python
def trim_to_chars(self, limit: int) -> Conversation:
    """把对话裁剪到不超过 limit 个字符，返回**新**对象，self 不变。

    规则：
    1. 所有 SYSTEM 消息永远保留；
    2. 其余消息从**最后一条**往前放，放不下就停（保留最近的上下文）；
    3. 如果 limit 小到连 SYSTEM 都放不下，只返回 SYSTEM 消息（宁可超，也不丢指令）。
    """
```

**验收测试**（贴进 `tests/test_messages.py` 的 `TestConversation` 里）：

```python
def test_trim_to_chars(self):
    conv = Conversation([
        Message(Role.SYSTEM, "sys"),                 # 3
        Message(Role.USER, "1234567890"),            # 10
        Message(Role.ASSISTANT, "abcdefghij"),       # 10
    ])
    self.assertEqual(len(conv.trim_to_chars(100)), 3)

    out = conv.trim_to_chars(15)      # sys(3) + 最后一条(10) = 13 ≤ 15
    self.assertEqual(len(out), 2)     # 再加 user 就 23 > 15
    self.assertIs(out[-1].role, Role.ASSISTANT)
    self.assertIs(out[0].role, Role.SYSTEM)

    tiny = conv.trim_to_chars(1)      # 连 sys 都放不下
    self.assertEqual(len(tiny), 1)
    self.assertIs(tiny[0].role, Role.SYSTEM)

    self.assertEqual(len(conv), 3)    # 原对象一条都没少
```

**提示**：从后往前遍历用 `reversed(self._messages)`；`total = sum(len(m) for m in kept)` 现算，别存字段。

---

### 做完这些，你应该能回答

- `frozen=True` 让对象获得了一种什么能力？为什么可变对象不能有它？
- `len()` 是谁在调用什么？为什么列表里放对象时打印的是 `__repr__`？
- 一个类没写 `__bool__` 也没写 `__len__`，`bool(obj)` 为什么永远是 `True`？
- `conv[:2]` 返回 `Conversation` 这个约定，好处具体是什么？

---

## Stage 2 · Provider 体系（下一个）

现在 `demo.py` 里的 `fake_reply()` 是个普通函数。Stage 2 要把它重构成：

```
LLMProvider（抽象基类）
├── EchoProvider        ← 本地回声，不花钱，测试用
├── OpenAIProvider      ← 真实调用，读环境变量里的 key
└── FakeProvider        ← 可以预设回复序列，专供单元测试
```

要求：

- `LLMProvider` 用 `abc.ABC` + `@abstractmethod` 定义 `chat()`，**子类必须实现**
- 公共逻辑（累计 token、算成本、记调用次数）放在基类 `chat()` 里，子类只实现 `_call()`
- `@classmethod from_env()` 工厂：`LLMProvider.from_env("openai")` 自动返回对的子类
- `@staticmethod` 做参数校验
- 上线时上层代码 `provider.chat(conv)` **一行都不用改**

这一关的重点是：**你会亲手体会"为什么函数换成类"**。因为函数版本每加一个 provider 就要改 `if/elif`，而类版本只要加一个文件。

---

## Stage 3 / 4 / 5 预告

- **Stage 3 · 工具系统**：`Tool` 抽象基类 + `TOOL_REGISTRY` 类属性注册 + `__call__` 让工具实例能直接当函数传给模型
- **Stage 4 · Agent 主循环**：`Agent` 组合 Provider + Tool + Conversation，跑「思考 → 调工具 → 再思考」的循环
- **Stage 5 · 可观测性**：`TimedMixin` + `LoggingMixin`，两个 mixin 同时挂上去，`print(Agent.__mro__)` 亲眼看 C3 怎么排的
