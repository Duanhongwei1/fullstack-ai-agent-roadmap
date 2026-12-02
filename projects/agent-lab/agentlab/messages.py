"""agentlab.messages —— 对话数据模型。

W04 面向对象 · Stage 1

这个文件里能找到的知识点（对着 W04 目录看）：

    §2   第一个类：__init__ / self        → Conversation.__init__
    §8   魔术方法                          → __repr__ __eq__ __hash__ __len__
                                             __getitem__ __iter__ __contains__
                                             __add__ __radd__
    §9   @property                         → total_chars / estimated_tokens
    §10  @dataclass(frozen=True)           → Message
    §11  Enum                              → Role

这里**故意没有**用到的：继承、super()、mixin、classmethod。
那是 Stage 2（Provider 体系）和 Stage 5（mixin）的事 —— 一个文件只教一件事，
你现在读的这一份是"数据"层面的 OOP。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from enum import Enum


# ---------------------------------------------------------------- #
# §11 Enum
# ---------------------------------------------------------------- #
class Role(str, Enum):
    """对话角色。

    为什么写成 `class Role(str, Enum)` 而不是 `class Role(Enum)`（★考点）:

    1. 混入 str 之后，json.dumps() 能直接序列化它 —— 不用写 default= 转换函数
    2. Role.USER == "user" 为 True，和老代码里的裸字符串比较不会翻车
    3. 后面接 FastAPI 时，它会被自动识别成一个"可选值"，写进 OpenAPI 文档

    枚举成员是单例：Role.USER is Role.USER 永远是 True。
    这保证了"角色"这种概念不会被误写成 'usr' / 'User' / 'users' 三种拼法。
    """

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"

    def __str__(self) -> str:
        # 默认 str(Role.USER) 会输出 'Role.USER'；改成值更贴近真实用法
        return self.value


# ---------------------------------------------------------------- #
# §10 @dataclass(frozen=True)  +  §8 魔术方法
# ---------------------------------------------------------------- #
@dataclass(frozen=True)
class Message:
    """一条对话消息。

    frozen=True 带来三件事:
        1. 不可变        → msg.content = "x" 直接抛 FrozenInstanceError
        2. 自动 __hash__ → 能放进 set / 当 dict 的 key（去重、做缓存键）
        3. 线程安全      → 不会被别的线程悄悄改掉

    ❗️ 易错点：如果只写 @dataclass（不 frozen）又自定义了 __eq__，
       Python 会把 __hash__ 设成 None，这个类就**不能进 set** 了。
       这就是 W04 §8 里说的 "__eq__ 与 __hash__ 联动"。
    """

    role: Role
    content: str
    name: str | None = None          # 工具消息会有 name，比如 "search"

    # -- 构造后加工 -------------------------------------------------
    def __post_init__(self) -> None:
        """__init__ 执行完之后、对象交付之前，Python 会自动调它。

        frozen 的数据类里想改字段，唯一合法出口是 object.__setattr__ ——
        这行代码看着像 hack，其实是官方推荐做法（dataclasses 文档里有写）。
        """
        if not isinstance(self.role, Role):
            if isinstance(self.role, str):            # 容错："user" → Role.USER
                object.__setattr__(self, "role", Role(self.role))
            else:
                raise TypeError(
                    f"role 必须是 Role 或 str，收到 {type(self.role).__name__}"
                )
        if not isinstance(self.content, str):
            raise TypeError(
                f"content 必须是 str，收到 {type(self.content).__name__}"
            )
        if self.name is not None and not isinstance(self.name, str):
            raise TypeError("name 必须是 str 或 None")

    # -- §8 魔术方法：显示 ------------------------------------------
    def __repr__(self) -> str:
        """面向开发者：日志、调试、pytest 失败信息、list 打印都用它。

        不写这个方法，日志里全是 <Message object at 0x7f3a...>，
        排查问题时等于瞎一半。
        """
        snippet = self.content.replace("\n", "\\n").replace("'", "\\'")
        if len(snippet) > 24:
            snippet = snippet[:21] + "..."
        who = f"{self.name}:" if self.name else ""
        # 故意不用 {snippet!r}：!r 会把已转义好的 \n 再转义一次，显示成 \\n
        return f"<Message {who}{self.role.value} '{snippet}'>"

    def __str__(self) -> str:
        """面向用户。没写的话会退回 __repr__。"""
        return f"[{self.role.value}] {self.content}"

    # -- §8 魔术方法：容器/运算语义 --------------------------------
    def __len__(self) -> int:
        """让 len(msg) = 消息的字符数。

        这样 sum(len(m) for m in conv) 就是"这段对话多长"，
        比写 sum(len(m.content) ...) 更自然 —— 这正是 W04 说的
        "写完魔术方法，类就像内置类型一样自然"。
        """
        return len(self.content)

    def __add__(self, other):
        """消息 + 消息 → 一段对话。

        返回 NotImplemented（而不是抛异常）是 Python 的约定：
        让解释器有机会去试 other.__radd__，两个都不认才报 TypeError。
        """
        if isinstance(other, Message):
            return Conversation([self, other])
        if isinstance(other, Conversation):
            return Conversation([self, *other])
        return NotImplemented

    # -- 便捷方法（不是魔术方法）-----------------------------------
    def with_content(self, content: str) -> Message:
        """frozen 不是"不能改"，而是"改了就换一个新的"。

        dataclasses.replace 会复制所有字段、只替换你指定的那个。
        这是函数式思维：宁可造新对象，也不要在原地改。
        """
        return replace(self, content=content)


# ---------------------------------------------------------------- #
# §2 第一个类（带状态的容器）  +  §8 / §9
# ---------------------------------------------------------------- #
class Conversation:
    """一段完整对话 —— 一个"有状态的容器"。

    这是本项目里第一次出现"状态"这个概念：
    方法每次被调用，都作用在同一个 self._messages 上。
    """

    def __init__(self, messages=()) -> None:
        # 注意这里用 [] 重新起一个，而不是 self._messages = messages。
        # 否则外部传进来的 list 被改了，你的对话会莫名其妙地变（别名 bug）。
        self._messages: list[Message] = []
        for m in messages:
            self.add(m)

    # -- 增 ---------------------------------------------------------
    def add(self, msg) -> Conversation:
        """加一条消息，**返回 self** 以支持链式调用：

            Conversation().add("你好").add(Message(Role.ASSISTANT, "你好呀"))

        conv.add("裸字符串") 的便利写法也很实用 —— 但注意，
        这种"接受多种类型"的宽容，代价是调用方容易写错，
        所以第 3 行立刻做了类型检查。
        """
        if isinstance(msg, str):
            msg = Message(Role.USER, msg)
        if not isinstance(msg, Message):
            raise TypeError(f"只能加 Message 或 str，收到 {type(msg).__name__}")
        self._messages.append(msg)
        return self

    def extend(self, msgs) -> Conversation:
        for m in msgs:
            self.add(m)
        return self

    # -- §8 容器协议 ------------------------------------------------
    def __len__(self) -> int:
        return len(self._messages)

    def __getitem__(self, index):
        """conv[0] → Message；conv[:2] → 新的 Conversation。

        切片返回同类型对象，是 list/str 都在遵守的约定。
        如果你返回 list，调用方就得多记一条规则。
        """
        if isinstance(index, slice):
            return Conversation(self._messages[index])
        return self._messages[index]

    def __iter__(self):
        """有了它就能 for m in conv —— 遍历的是消息，不是容器本身。"""
        return iter(self._messages)

    def __contains__(self, item) -> bool:
        """conv 里"包含"什么？这里给了两种解释：

            Role.USER in conv      → 有没有用户说过话
            "退款" in conv          → 对话里提过"退款"没有

        同时支持两种类型，靠 isinstance 分派 —— 这就是鸭子类型的日常形态。
        """
        if isinstance(item, Role):
            return any(m.role is item for m in self._messages)
        if isinstance(item, str):
            return any(item in m.content for m in self._messages)
        return False

    def __add__(self, other):
        """conv + msg / conv + conv，返回新对话，不改原来的。"""
        if isinstance(other, Message):
            return Conversation([*self._messages, other])
        if isinstance(other, Conversation):
            return Conversation([*self._messages, *other._messages])
        return NotImplemented

    def __repr__(self) -> str:
        return f"<Conversation {len(self)} msgs, {self.total_chars} chars>"

    # -- §9 @property：派生数据 -------------------------------------
    @property
    def total_chars(self) -> int:
        """总和、平均值这类东西**不要存字段**，永远现算。

        存了就会出现"改了 A 忘了改 B"的不一致 bug。
        这是 @property 在工程里最实在的用途，比"加校验"更常用。
        """
        return sum(len(m) for m in self._messages)

    @property
    def estimated_tokens(self) -> int:
        """粗估 token 数。真实项目里都用这个数先算预算，再调 API。

        业界经验值：英文约 4 字符 / token，中文约 1.5 字符 / token。
        这里用 3 当折中，够用来做"上下文会不会超长"的判断。
        """
        return self.total_chars // 3

    @property
    def last(self) -> Message | None:
        return self._messages[-1] if self._messages else None

    # -- 业务方法 ---------------------------------------------------
    def by_role(self, role: Role) -> list[Message]:
        return [m for m in self._messages if m.role is role]

    def to_payload(self) -> list[dict]:
        """转成 OpenAI / Anthropic 那一类 API 要的格式。

        这里是"对象 → 外部格式"的边界转换点。
        Stage 4 之后所有对外通信都从这一个方法出，改格式只改这里。
        """
        payload = []
        for m in self._messages:
            item: dict = {"role": m.role.value, "content": m.content}
            if m.name:
                item["name"] = m.name
            payload.append(item)
        return payload

    def to_json(self, indent: int = 2) -> str:
        """注意 json.dumps 能直接吃 Role —— 因为 Role 继承了 str。

        如果 Role 只是普通 Enum，这里就得写
        json.dumps(payload, default=lambda o: o.value)，每处调用都要写一遍。
        """
        return json.dumps(self.to_payload(), ensure_ascii=False, indent=indent)

    def clone(self) -> Conversation:
        """浅拷贝。Message 是不可变的，所以"浅"在这里是安全的。"""
        return Conversation(self._messages.copy())
