"""Stage 1 演示：不装任何第三方库，跑一遍"对话流水"。

运行方式：
    cd projects/agent-lab
    python3 demo.py

你会看到：数据模型怎么被造出来、怎么被打印、怎么变成 API 要的格式。
Stage 2 会把 fake_reply() 这个函数重构成 Provider 类体系 ——
到那时你才会真正明白"为什么要用类"。
"""

import json

from agentlab.messages import Conversation, Message, Role


def fake_reply(conv: Conversation) -> Message:
    """一个"假大模型"：把用户最后一句话回声一遍。

    注意这是个**普通函数**。Stage 2 的任务就是把它重构成类，
    并且让上层代码一行都不用改 —— 那才是多态的意义。
    """
    last_user = None
    for m in reversed(conv):
        if m.role is Role.USER:
            last_user = m
            break
    if last_user is None:
        return Message(Role.ASSISTANT, "（没看到你说什么）")
    return Message(
        Role.ASSISTANT,
        f"你说的是「{last_user.content}」，这句话有 {len(last_user)} 个字符。",
    )


def rule(title: str) -> None:
    # 中文占两个字符宽，按显示宽度补齐，否则分隔线会参差
    width = sum(2 if ord(c) > 127 else 1 for c in title)
    print()
    print(f"── {title} " + "─" * max(0, 56 - width))


def main() -> None:
    print("=" * 60)
    print(" agent-lab · Stage 1 demo")
    print("=" * 60)

    # 1) 造对话 —— 两种加消息的写法都支持
    conv = Conversation()
    conv.add("你好，我是新来的。")                          # 裸字符串 → 自动当 user
    conv.add(Message(Role.SYSTEM, "你是一个简洁的客服助手。"))
    conv.add(Message(Role.ASSISTANT, "你好，有什么可以帮你？"))

    rule("对话记录")
    print(conv)
    for i, m in enumerate(conv):
        print(f"  [{i}] {m!r}")

    # 2) 派生属性是现算的，不是存字段 —— 改内容，数字立刻跟着变
    rule("统计（派生属性）")
    print(f"  条数        : {len(conv)}")
    print(f"  总字符      : {conv.total_chars}")
    print(f"  粗估 tokens : {conv.estimated_tokens}")
    print(f"  最后一条    : {conv.last!r}")

    # 3) 跑一轮"对话" —— 函数式写法
    rule("跑一轮对话（函数式写法）")
    conv.add("帮我查一下订单 12345 的状态。")
    reply = fake_reply(conv)
    conv.add(reply)
    print(f"  model → {reply!r}")

    # 4) 转成 API 要的格式
    rule("发给模型的 payload")
    print(conv.to_json())

    # 5) 魔术方法：+ / 切片 / 成员判断
    rule("魔术方法演示")
    extra = Message(Role.USER, "谢谢！") + Message(Role.ASSISTANT, "不客气～")
    print(f"  msg + msg      → {extra!r}")
    print(f"  conv + conv    → {(conv + extra)!r}")
    print(f"  conv[:2]       → {conv[:2]!r}")
    print(f"  Role.USER in conv   → {Role.USER in conv}")
    print(f"  '订单' in conv       → {'订单' in conv}")

    # 6) frozen 不是"不能改"，是"改了就换一个新的"
    rule("frozen 数据类")
    m0 = conv[0]
    try:
        m0.content = "偷偷改掉"
    except Exception as e:                    # dataclasses.FrozenInstanceError
        print(f"  直接赋值 → {type(e).__name__}: {e}")
    m1 = m0.with_content("你好，我是昨天入住的客人。")
    print(f"  replace 后 → {m1!r}")
    print(f"  原对象没变 → {m0!r}")

    # 7) hash / 去重 —— frozen 带来的能力
    rule("hash 与去重")
    a = Message(Role.USER, "重复的一句话")
    b = Message(Role.USER, "重复的一句话")
    print(f"  a == b          → {a == b}")
    print(f"  hash(a)==hash(b)→ {hash(a) == hash(b)}")
    print(f"  set 去重        → {len({a, b})} 条（两条相同只留一条）")

    rule("Stage 1 完成")
    print("  下一步：Stage 2 —— 把 fake_reply() 重构成 Provider 类体系")
    print("  详见 TASKS.md")
    print()


if __name__ == "__main__":
    main()
