"""Optional streaming terminal for firmware with a native VT100 line editor."""
from __future__ import annotations

import contextlib
import os
import queue
import re
import sys
import threading
from dataclasses import dataclass
from typing import Callable, Iterator

PASTE_START = b"\x1b[200~"
PASTE_END = b"\x1b[201~"
ENABLE_PASTE = b"\x1b[?2004h"
DISABLE_PASTE = b"\x1b[?2004l"
DOUBLE_ESC = b"\x1b\x1b"
LEFT, RIGHT = b"\x1b[D", b"\x1b[C"
LOCAL_EXIT = b".exit"
RECALL = re.compile(rb" *[0-9]+\. *\Z")
KEYS = {
    LEFT: LEFT,
    RIGHT: RIGHT,
    b"\x1bOD": LEFT,        # Application cursor-key mode.
    b"\x1bOC": RIGHT,
    b"\x1b[3~": b"\x7f",    # Terminal forward Delete -> firmware DEL.
    DOUBLE_ESC: DOUBLE_ESC,
}


@dataclass(frozen=True)
class Action:
    kind: str
    data: bytes = b""


class Keyboard:
    """Framing only. All cursor movement and program editing live in firmware."""

    def __init__(self) -> None:
        self.escape = bytearray()
        self.pasting = False
        self.paste_tail = bytearray()
        self.paste_has_text = False
        self.dot = bytearray()
        self.line = bytearray()
        self.changed = False
        self.recalled = False
        self.after_cr = False
        self.closed = False

    @staticmethod
    def _emit(out: list[Action], data: bytes) -> None:
        if not data:
            return
        if out and out[-1].kind == "send":
            out[-1] = Action("send", out[-1].data + data)
        else:
            out.append(Action("send", data))

    def _add(self, out: list[Action], data: bytes, *, paste: bool = False) -> None:
        if not self.changed:
            if len(self.line) + len(data) <= 80 and all(32 <= x < 127 for x in data):
                self.line.extend(data)
            else:
                self.changed = True
        if paste:
            self.paste_has_text = self.paste_has_text or bool(data)
            self.paste_tail.extend(data)
            if len(self.paste_tail) >= 63:
                self._emit(out, bytes(self.paste_tail))
                self.paste_tail.clear()
        else:
            self._emit(out, data)

    def _flush_dot(self, out: list[Action]) -> None:
        self._add(out, bytes(self.dot))
        self.dot.clear()

    def _submit(self, out: list[Action], *, paste: bool) -> None:
        if not paste and self.dot == LOCAL_EXIT:
            self.dot.clear()
            self.closed = True
            out.append(Action("quit"))
            return
        self._flush_dot(out)
        out.append(Action("submit", bytes(self.paste_tail) + b"\r"))
        self.paste_tail.clear()
        self.paste_has_text = False
        self.recalled = not self.changed and RECALL.fullmatch(self.line) is not None
        self.line.clear()
        self.changed = False

    def _newline(self, out: list[Action], key: int, *, paste: bool) -> None:
        if not (key == 10 and self.after_cr):
            self._submit(out, paste=paste)
        self.after_cr = key == 13

    def _plain(self, out: list[Action], key: int) -> None:
        if key in (10, 13):
            self._newline(out, key, paste=self.pasting)
            return
        self.after_cr = False
        if self.pasting:
            # Serial BASIC text only: no host shortcuts or embedded control codes.
            if 32 <= key < 127:
                self._add(out, bytes((key,)), paste=True)
            return
        if key == 4:  # Immediate local exit. Double-Esc still clears the board line.
            self.closed = True
            out.append(Action("abort"))
            return
        if key == 3:
            self._flush_dot(out)
            self.changed = True
            out.append(Action("interrupt", b"\x03"))
            return
        if key in (8, 127):
            self._flush_dot(out)
            self._add(out, b"\x08")
            return
        if self.dot or (key == ord(".") and not self.line and not self.changed and not self.recalled):
            self.dot.append(key)
            if LOCAL_EXIT.startswith(self.dot):
                return
            self._flush_dot(out)
            return
        self._add(out, bytes((key,)))

    def _special(self, out: list[Action], token: bytes) -> None:
        self.after_cr = False
        if token == PASTE_START:
            self._flush_dot(out)
            self.pasting = True
        elif token == PASTE_END:
            if self.paste_has_text:
                self._submit(out, paste=True)
            self.pasting = False
        elif not self.pasting:
            self._flush_dot(out)
            self._add(out, KEYS[token])

    def feed(self, chunk: bytes) -> list[Action]:
        out: list[Action] = []
        for key in chunk:
            if self.closed:
                break
            self.escape.append(key)
            while self.escape and not self.closed:
                tokens = (PASTE_END, *KEYS) if self.pasting else (PASTE_START, *KEYS)
                current = bytes(self.escape)
                if current in tokens:
                    self.escape.clear()
                    self._special(out, current)
                elif any(token.startswith(current) for token in tokens):
                    break
                else:
                    self._plain(out, self.escape.pop(0))
        return out


class PromptGate:
    """Pace submitted lines on the real console prompt, including >30. recalls."""

    def __init__(self) -> None:
        self.ready = threading.Event()
        self.at_line_start = True

    def observe(self, data: bytes) -> None:
        for byte in data:
            if self.at_line_start and byte in (ord(">"), ord("?")):
                self.ready.set()
            self.at_line_start = byte in (10, 13)


@contextlib.contextmanager
def _raw_windows(input_fd: int, output_fd: int) -> Iterator[None]:
    """Get byte-transparent pipes or enable native Windows VT console modes."""
    if sys.platform != "win32":
        yield
        return
    import ctypes as c
    import ctypes.wintypes as w
    import msvcrt

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.GetConsoleMode.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
    kernel.GetConsoleMode.restype = w.BOOL
    kernel.SetConsoleMode.argtypes = [w.HANDLE, w.DWORD]
    kernel.SetConsoleMode.restype = w.BOOL
    with contextlib.ExitStack() as undo:
        for fd in {input_fd, output_fd}:
            undo.callback(msvcrt.setmode, fd, msvcrt.setmode(fd, os.O_BINARY))
        for fd, apply in (
            (input_fd, lambda mode: (mode & ~0x0007) | 0x0200),
            (output_fd, lambda mode: mode | 0x0004),
        ):
            handle = msvcrt.get_osfhandle(fd)
            previous = w.DWORD()
            if kernel.GetConsoleMode(handle, c.byref(previous)):
                if not kernel.SetConsoleMode(handle, apply(previous.value)):
                    raise c.WinError(c.get_last_error())
                undo.callback(kernel.SetConsoleMode, handle, previous.value)
        yield


def run(send: Callable[[bytes], None], receive: Callable[[], bytes]) -> int:
    """Run using the existing Ai8051U HID send/receive functions."""
    actions: queue.Queue[Action] = queue.Queue()
    errors: queue.SimpleQueue[Exception] = queue.SimpleQueue()
    done = threading.Event()
    gate = PromptGate()
    abort = threading.Event()
    keyboard = Keyboard()
    input_fd = sys.stdin.fileno()
    output = sys.stdout.buffer
    output_lock = threading.Lock()

    def display(data: bytes) -> None:
        with output_lock:
            output.write(data)
            output.flush()

    def fail(error: Exception) -> None:
        errors.put(error)
        done.set()
        actions.put(Action("quit"))

    def drain_board() -> None:
        try:
            while not done.is_set():
                data = receive()
                if data:
                    display(data)
                    gate.observe(data)
        except Exception as error:
            if not done.is_set():
                fail(error)

    def drain_keyboard() -> None:
        try:
            while not done.is_set():
                data = os.read(input_fd, 256)
                if not data:
                    actions.put(Action("eof"))
                    return
                for action in keyboard.feed(data):
                    if action.kind == "abort":
                        abort.set()
                        done.set()
                        actions.put(Action("quit"))
                        return
                    actions.put(action)
                    if action.kind == "quit":
                        return
        except OSError as error:
            if not done.is_set():
                fail(error)

    def await_prompt() -> bool:
        while not done.is_set():
            if gate.ready.wait(0.05):
                return True
        return False

    with _raw_windows(input_fd, output.fileno()):
        board = threading.Thread(target=drain_board, daemon=True, name="basic-hid-input")
        input_thread = threading.Thread(target=drain_keyboard, daemon=True, name="basic-keyboard")
        display(ENABLE_PASTE)
        board.start()
        try:
            send(b"\r")  # Same initial HID wakeup as the existing terminal.
            input_thread.start()
            while not done.is_set():
                action = actions.get()
                if action.kind == "quit":
                    break
                if action.kind == "eof":
                    gate.ready.wait(1.0)
                    break
                if action.kind != "interrupt" and not await_prompt():
                    break
                if action.kind == "submit":
                    gate.ready.clear()
                for i in range(0, len(action.data), 63):
                    send(action.data[i : i + 63])
        except KeyboardInterrupt:
            return 130
        except OSError as error:
            errors.put(error)
        finally:
            if abort.is_set() and gate.ready.is_set():
                # Abandon the board's pending edit without pressing Enter.
                try:
                    send(DOUBLE_ESC)
                except OSError as error:
                    errors.put(error)
            done.set()
            board.join(1.0)
            display(DISABLE_PASTE)
    if not errors.empty():
        print(f"Native BASIC terminal: {errors.get()}", file=sys.stderr)
        return 1
    return 0
