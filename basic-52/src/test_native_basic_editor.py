"""Offline keyboard-framing/prompt tests. No HID module is opened."""
import unittest

from native_basic_editor import Action, Keyboard, PromptGate


def framing(*frames: bytes) -> tuple[tuple[str, bytes], ...]:
    keyboard = Keyboard()
    result: list[tuple[str, bytes]] = []
    for frame in frames:
        for action in keyboard.feed(frame):
            if result and action.kind == result[-1][0] == "send":
                result[-1] = ("send", result[-1][1] + action.data)
            else:
                result.append((action.kind, action.data))
    return tuple(result)


class NativeKeyboardTests(unittest.TestCase):
    def test_raw_arrow_insert_delete(self):
        self.assertEqual(
            framing(b"30.\r", b"\x1b", b"[D\x1b[D9", b"\x1bOC\x1b[3~", b"\r"),
            (
                ("send", b"30."), ("submit", b"\r"),
                ("send", b"\x1b[D\x1b[D9\x1b[C\x7f"), ("submit", b"\r"),
            ),
        )

    def test_backspace_double_escape_and_interrupt(self):
        self.assertEqual(
            framing(b"A\x7fB\x08\x1b", b"\x1b", b"\x03C\r"),
            (("send", b"A\x08B\x08\x1b\x1b"), ("interrupt", b"\x03"),
             ("send", b"C"), ("submit", b"\r")),
        )

    def test_ordinary_input_crlf_is_single_submit(self):
        self.assertEqual(framing(b"PRINT 1\r", b"\nPRINT 2\n"),
                         (("send", b"PRINT 1"), ("submit", b"\r"),
                          ("send", b"PRINT 2"), ("submit", b"\r")))

    def test_bracketed_paste_framing_is_fragmentation_independent(self):
        raw = b"\x1b[200~10 PRINT 42\r\n20 END\nRUN\x1b[201~"
        expected = (("submit", b"10 PRINT 42\r"), ("submit", b"20 END\r"), ("submit", b"RUN\r"))
        self.assertEqual(framing(raw), expected)
        for i in range(len(raw)):
            with self.subTest(split=i):
                self.assertEqual(framing(raw[:i], raw[i:]), expected)

    def test_paste_no_extra_empty_final_line(self):
        self.assertEqual(framing(b"\x1b[200~A\r\n\x1b[201~"), (("submit", b"A\r"),))
        self.assertEqual(framing(b"\x1b[200~\x1b[201~"), ())
        self.assertEqual(framing(b"PR\x1b[200~\x1b[201~INT"),
                         (("send", b"PRINT"),))
        self.assertEqual(framing(b"\x1b[200~A\x1b[3~B\x1b[201~"), (("submit", b"AB\r"),))
        self.assertEqual(framing(b"\x1b[200~" + b"X" * 63 + b"\x1b[201~"),
                         (("send", b"X" * 63), ("submit", b"\r")))

    def test_terminal_exit_is_local_and_not_a_paste_command(self):
        self.assertEqual(framing(b".e", b"xit\r"), (("quit", b""),))
        self.assertEqual(framing(b"X\x04not-sent"), (("send", b"X"), ("abort", b"")))
        self.assertEqual(framing(b".EX\r"), (("send", b".EX"), ("submit", b"\r")))
        self.assertEqual(framing(b".e\x7f"), (("send", b".e\x08"),))
        self.assertEqual(framing(b"\x1b[200~.exit\x04\x1b[201~"), (("submit", b".exit\r"),))
        self.assertEqual(framing(b"30.\r.exit\r"),
                         (("send", b"30."), ("submit", b"\r"),
                          ("send", b".exit"), ("submit", b"\r")))

    def test_prompt_gate_uses_firmware_output(self):
        gate = PromptGate()
        gate.observe(b"USB>\r")
        self.assertFalse(gate.ready.is_set())
        gate.observe(b"\nREADY\r\n")
        self.assertFalse(gate.ready.is_set())
        gate.observe(b">")
        self.assertTrue(gate.ready.is_set())
        gate.ready.clear()
        gate.observe(b"30.\r\n>30     PRINT 246")
        self.assertTrue(gate.ready.is_set())
        gate.ready.clear()
        gate.observe(b"\r\n?")
        self.assertTrue(gate.ready.is_set())

    def test_double_escape_is_atomic_on_the_wire(self):
        keyboard = Keyboard()
        self.assertEqual(keyboard.feed(b"\x1b"), [])
        self.assertEqual(keyboard.feed(b"\x1b"), [Action("send", b"\x1b\x1b")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
