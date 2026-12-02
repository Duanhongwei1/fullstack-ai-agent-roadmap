"""Stage 1 的验收测试 —— 用标准库 unittest，不需要装任何东西。

运行：
    cd projects/agent-lab
    python3 -m unittest discover -s tests -v

全部 OK 说明 Stage 1 的代码真的按规格在跑。
"""

import json
import unittest
from dataclasses import FrozenInstanceError

from agentlab.messages import Conversation, Message, Role


class TestRole(unittest.TestCase):
    def test_inherits_str_so_json_works(self):
        # 这是 str 混入的第一大好处：json 不用写 default=
        self.assertEqual(json.dumps({"role": Role.USER}), '{"role": "user"}')

    def test_compares_equal_to_bare_string(self):
        self.assertEqual(Role.USER, "user")
        self.assertTrue(Role.USER == "user")

    def test_str_returns_value(self):
        self.assertEqual(str(Role.ASSISTANT), "assistant")
        self.assertEqual(f"{Role.TOOL}", "tool")

    def test_members_are_singletons(self):
        self.assertIs(Role.USER, Role.USER)

    def test_lookup_by_value_and_name(self):
        self.assertIs(Role("system"), Role.SYSTEM)
        self.assertEqual(Role.USER.name, "USER")
        self.assertEqual(Role.USER.value, "user")

    def test_bad_value_raises(self):
        with self.assertRaises(ValueError):
            Role("usr")          # 拼错立刻炸，这就是枚举存在的意义


class TestMessage(unittest.TestCase):
    def test_builds_and_normalizes_role(self):
        m = Message("user", "你好")          # 传裸字符串应当自动转 Role
        self.assertIsInstance(m.role, Role)
        self.assertIs(m.role, Role.USER)

    def test_wrong_content_type_raises(self):
        with self.assertRaises(TypeError):
            Message(Role.USER, 123)
        with self.assertRaises(TypeError):
            Message(123, "hi")               # 非 str 非 Role 的 role 也不行

    def test_frozen_blocks_assignment(self):
        m = Message(Role.USER, "你好")
        with self.assertRaises(FrozenInstanceError):
            m.content = "改掉"

    def test_replace_makes_new_object(self):
        m = Message(Role.USER, "你好")
        n = m.with_content("再见")
        self.assertEqual(m.content, "你好")     # 原对象不受影响
        self.assertEqual(n.content, "再见")
        self.assertIsNot(m, n)

    def test_repr_is_readable_and_filters_through_container(self):
        m = Message(Role.USER, "你好")
        self.assertEqual(repr(m), "<Message user '你好'>")
        # 关键：list 打印用的是元素的 __repr__，不是 __str__
        self.assertEqual(str([m]), "[<Message user '你好'>]")

    def test_repr_handles_tool_name_and_newline(self):
        m = Message(Role.TOOL, "第一行\n第二行", name="search")
        self.assertEqual(repr(m), "<Message search:tool '第一行\\n第二行'>")

    def test_repr_truncates_long_content(self):
        m = Message(Role.USER, "x" * 50)
        self.assertEqual(repr(m), "<Message user '" + "x" * 21 + "...'>")

    def test_len_is_content_length(self):
        self.assertEqual(len(Message(Role.USER, "你好")), 2)
        self.assertEqual(sum(len(x) for x in [Message(Role.USER, "abc"),
                                              Message(Role.USER, "de")]), 5)

    def test_equality_and_hash(self):
        a = Message(Role.USER, "同一句")
        b = Message(Role.USER, "同一句")
        c = Message(Role.USER, "另一句")
        self.assertEqual(a, b)
        self.assertEqual(hash(a), hash(b))
        self.assertNotEqual(a, c)
        self.assertEqual(len({a, b, c}), 2)      # frozen 才能进 set 去重

    def test_message_plus_message_gives_conversation(self):
        conv = Message(Role.USER, "a") + Message(Role.ASSISTANT, "b")
        self.assertIsInstance(conv, Conversation)
        self.assertEqual(len(conv), 2)

    def test_plus_incompatible_type_returns_notimplemented(self):
        # 约定：不认识就返回 NotImplemented，让解释器去试 __radd__，最终抛 TypeError
        self.assertIs(Message(Role.USER, "a").__add__(42), NotImplemented)
        with self.assertRaises(TypeError):
            Message(Role.USER, "a") + 42


class TestConversation(unittest.TestCase):
    def setUp(self):
        self.conv = Conversation().add("你好").add("再见")

    def test_add_returns_self_for_chaining(self):
        c = Conversation()
        self.assertIs(c.add("a"), c)

    def test_add_rejects_unknown_type(self):
        with self.assertRaises(TypeError):
            self.conv.add(123)

    def test_bare_string_becomes_user_message(self):
        self.assertIs(self.conv[0].role, Role.USER)

    def test_len_and_iter(self):
        self.assertEqual(len(self.conv), 2)
        self.assertEqual([m.content for m in self.conv], ["你好", "再见"])

    def test_getitem_index_and_slice(self):
        self.assertIsInstance(self.conv[0], Message)
        part = self.conv[:1]                     # 切片返回同类型对象
        self.assertIsInstance(part, Conversation)
        self.assertEqual(len(part), 1)

    def test_contains_two_kinds_of_meaning(self):
        self.assertIn(Role.USER, self.conv)
        self.assertNotIn(Role.TOOL, self.conv)
        self.assertIn("再", self.conv)
        self.assertNotIn("退款", self.conv)

    def test_add_operator_does_not_mutate(self):
        other = Message(Role.ASSISTANT, "在的")
        merged = self.conv + other
        self.assertEqual(len(self.conv), 2)     # 原来的没变
        self.assertEqual(len(merged), 3)

    def test_derived_properties(self):
        self.assertEqual(self.conv.total_chars, 4)
        self.assertEqual(self.conv.estimated_tokens, 4 // 3)

    def test_derived_property_updates_automatically(self):
        before = self.conv.total_chars
        self.conv.add("好")
        self.assertEqual(self.conv.total_chars, before + 1)

    def test_to_payload_shape(self):
        conv = Conversation([
            Message(Role.SYSTEM, "sys"),
            Message(Role.TOOL, "结果", name="search"),
        ])
        self.assertEqual(conv.to_payload(), [
            {"role": "system", "content": "sys"},
            {"role": "tool", "content": "结果", "name": "search"},
        ])

    def test_to_json_is_utf8_not_escaped(self):
        text = Conversation([Message(Role.USER, "中文")]).to_json()
        self.assertIn("中文", text)

    def test_clone_is_independent(self):
        copy = self.conv.clone()
        copy.add("新的一条")
        self.assertEqual(len(self.conv), 2)
        self.assertEqual(len(copy), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
