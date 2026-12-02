"""agent-lab —— 一个纯标准库手写的迷你 Agent 运行时。

学习项目，对应 W04 面向对象。零第三方依赖。
"""

from .messages import Conversation, Message, Role

__all__ = ["Conversation", "Message", "Role"]
__version__ = "0.1.0"
