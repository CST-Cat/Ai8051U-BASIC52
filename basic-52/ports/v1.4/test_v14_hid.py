#!/usr/bin/env python3
"""Ai8051U BASIC-52 V1.4 beta4 USB-HID acceptance; defaults to offline tests."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
import time
import unittest
from pathlib import Path
from typing import Callable, Protocol

VERSION = "v1.4beta4"
BANNER = b"*MCS-51(tm) BASIC V1.4.beta4/RD2*"
REPORT_BYTES = 65
MAX_PAYLOAD = 63
HID_PREFIX = r"\\?\hid#vid_34bf&pid_ff01"
LEFT, RIGHT = b"\x1b[D", b"\x1b[C"
DELETE, BACKSPACE, DOUBLE_ESC = b"\x7f", b"\x08", b"\x1b\x1b"
CSI = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")
PROMPT = re.compile(rb"(?:^|\r|\n)[ \t]*>[ \t]*\Z")
BASIC_ERROR = re.compile(rb"(?:^|\r|\n)[ \t]*ERROR:", re.I)


def encode(payload: bytes) -> bytes:
    if not 0 <= len(payload) <= MAX_PAYLOAD:
        raise ValueError("HID payload does not fit a 65-byte report")
    return bytes((0, len(payload))) + payload + bytes(MAX_PAYLOAD - len(payload))


def decode(report: bytes) -> bytes:
    if not 2 <= len(report) <= REPORT_BYTES or report[0] != 0:
        raise ValueError(f"malformed report ID or size: {report.hex()}")
    n = report[1]
    if n > MAX_PAYLOAD or n + 2 > len(report):
        raise ValueError(f"malformed report payload size: {report.hex()}")
    return report[2 : n + 2]


def visible(data: bytes) -> bytes:
    """Remove output CSI only for matching; never edits transmitted bytes."""
    return CSI.sub(b"", data)


def line(data: bytes, content: bytes) -> bool:
    return any(part.strip() == content for part in visible(data).splitlines())


def stored_line(data: bytes, number: int, value: int) -> bool:
    pattern = rb"[ \t]*>?[ \t]*%d[ \t]+PRINT[ \t]+%d[ \t]*" % (number, value)
    return any(re.fullmatch(pattern, part, re.I) for part in visible(data).splitlines())


def has_prompt(data: bytes) -> bool:
    return PROMPT.search(visible(data)) is not None


def has_version(data: bytes) -> bool:
    return line(data, BANNER) and line(data, b"READY") and has_prompt(data)


class Transport(Protocol):
    def write_report(self, report: bytes) -> None: ...
    def read_report(self, timeout_ms: int) -> bytes | None: ...


class AcceptanceError(RuntimeError):
    """Expected response did not come from the board."""


class WinHID:
    """Windows overlapped I/O for the same HID interface as win_basic.py."""

    def __init__(self, path: str) -> None:
        if sys.platform != "win32":
            raise OSError("physical HID mode requires native Windows")
        if not path.lower().startswith(HID_PREFIX):
            raise ValueError("pass an explicit Ai8051U HID interface (VID_34BF, PID_FF01)")
        import ctypes as c
        import ctypes.wintypes as w

        class Overlapped(c.Structure):
            _fields_ = [
                ("Internal", c.c_size_t),
                ("InternalHigh", c.c_size_t),
                ("Offset", w.DWORD),
                ("OffsetHigh", w.DWORD),
                ("hEvent", w.HANDLE),
            ]

        k = c.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [
            w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE
        ]
        k.CreateFileW.restype = w.HANDLE
        k.CreateEventW.argtypes = [c.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
        k.CreateEventW.restype = w.HANDLE
        k.CloseHandle.argtypes = [w.HANDLE]
        k.CloseHandle.restype = w.BOOL
        k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        k.WaitForSingleObject.restype = w.DWORD
        io_args = [w.HANDLE, c.c_void_p, w.DWORD, c.POINTER(w.DWORD), c.POINTER(Overlapped)]
        k.ReadFile.argtypes = k.WriteFile.argtypes = io_args
        k.ReadFile.restype = k.WriteFile.restype = w.BOOL
        k.GetOverlappedResult.argtypes = [
            w.HANDLE, c.POINTER(Overlapped), c.POINTER(w.DWORD), w.BOOL
        ]
        k.GetOverlappedResult.restype = w.BOOL
        k.CancelIoEx.argtypes = [w.HANDLE, c.POINTER(Overlapped)]
        k.CancelIoEx.restype = w.BOOL
        handle = k.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000000, None)
        if not handle or handle == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        self.k, self.c, self.w, self.overlapped, self.handle = k, c, w, Overlapped, handle

    def __enter__(self) -> WinHID:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.k.CloseHandle(self.handle)

    def _io(self, operation: object, buf: object, timeout_ms: int) -> int | None:
        k, c = self.k, self.c
        event = k.CreateEventW(None, True, False, None)
        if not event:
            raise c.WinError(c.get_last_error())
        ov = self.overlapped()
        ov.hEvent = event
        n = self.w.DWORD()
        try:
            if operation(self.handle, buf, len(buf), c.byref(n), c.byref(ov)):
                return n.value
            error = c.get_last_error()
            if error != 997:  # ERROR_IO_PENDING
                raise c.WinError(error)
            wait = k.WaitForSingleObject(event, timeout_ms)
            if wait == 0:  # WAIT_OBJECT_0
                if not k.GetOverlappedResult(self.handle, c.byref(ov), c.byref(n), False):
                    raise c.WinError(c.get_last_error())
                return n.value
            wait_error = c.get_last_error()
            k.CancelIoEx(self.handle, c.byref(ov))
            # Drain the pending request before freeing ctypes buffers and the event.
            completed = k.GetOverlappedResult(self.handle, c.byref(ov), c.byref(n), True)
            if wait != 258:  # WAIT_TIMEOUT
                raise c.WinError(wait_error)
            if completed:
                return n.value  # Completion won the cancellation race.
            error = c.get_last_error()
            if error != 995:  # ERROR_OPERATION_ABORTED
                raise c.WinError(error)
            return None
        finally:
            k.CloseHandle(event)

    def write_report(self, report: bytes) -> None:
        if len(report) != REPORT_BYTES:
            raise ValueError("a HID write must be 65 bytes")
        buf = self.c.create_string_buffer(report, REPORT_BYTES)
        if self._io(self.k.WriteFile, buf, 2000) != REPORT_BYTES:
            raise OSError("incomplete or timed-out HID write")

    def read_report(self, timeout_ms: int) -> bytes | None:
        buf = self.c.create_string_buffer(REPORT_BYTES)
        n = self._io(self.k.ReadFile, buf, timeout_ms)
        return buf.raw[:n] if n else None


class Acceptance:
    def __init__(self, transport: Transport, timeout: float, trace: list[dict[str, str]]) -> None:
        self.transport = transport
        self.timeout = timeout
        self.trace = trace

    def exchange(self, name: str, payload: bytes, valid: Callable[[bytes], bool]) -> bytes:
        tx = encode(payload)
        self.trace.append({"step": name, "direction": "TX", "report_hex": tx.hex()})
        self.transport.write_report(tx)
        data = bytearray()
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            left_ms = max(1, min(200, int((deadline - time.monotonic()) * 1000)))
            frame = self.transport.read_report(left_ms)
            if frame is None:
                continue
            self.trace.append({"step": name, "direction": "RX", "report_hex": frame.hex()})
            data.extend(decode(frame))
            response = bytes(data)
            if len(data) > 65536:
                raise AcceptanceError(f"{name}: received more than 64 KiB without a result")
            if valid(response):
                if BASIC_ERROR.search(visible(response)):
                    raise AcceptanceError(f"{name}: BASIC error: {response[-512:]!r}")
                return response
            if has_prompt(response) and BASIC_ERROR.search(visible(response)):
                raise AcceptanceError(f"{name}: BASIC error: {response[-512:]!r}")
        raise AcceptanceError(f"{name}: response timeout or assertion failed: {bytes(data[-512:])!r}")

    def command(
        self, name: str, payload: bytes, predicate: Callable[[bytes], bool] = lambda _: True
    ) -> bytes:
        if not payload or payload.endswith(b"\r"):
            raise ValueError("command expects raw input without the final CR")
        return self.exchange(name, payload + b"\r", lambda d: has_prompt(d) and predicate(d))

    def run(self) -> list[str]:
        # Only this neutral CR is sent before an exact fresh beta4 boot handshake.
        self.exchange("fresh beta4 boot banner, READY, prompt", b"\r", has_version)
        self.command("PRINT short", b"PRINT 2+3", lambda d: line(d, b"5"))
        self.command("PRINT longer", b"PRINT 123+456", lambda d: line(d, b"579"))
        self.command(
            "raw Backspace", b"PRINT 6109" + BACKSPACE, lambda d: line(d, b"610")
        )
        self.command(
            "raw double ESC clears unsubmitted input",
            b"PRINT 1337" + DOUBLE_ESC + b"PRINT 2718",
            lambda d: line(d, b"2718") and not line(d, b"1337"),
        )
        self.command("explicitly select RAM", b"RAM")
        self.command("clear volatile program", b"NEW")
        for no, value in ((10, b"PRINT 42"), (30, b"PRINT 246"), (40, b"END")):
            self.command(f"enter BASIC line {no}", str(no).encode() + b" " + value)
        self.command(
            "LIST before editing", b"LIST",
            lambda d: stored_line(d, 10, 42) and stored_line(d, 30, 246),
        )
        self.command(
            "RUN before editing", b"RUN", lambda d: line(d, b"42") and line(d, b"246"),
        )
        self.exchange("30. recalls stored line", b"30.\r", lambda d: stored_line(d, 30, 246))
        # At end of 246, left twice -> 2|46; insert '9' -> 29|46;
        # right -> 294|6; Delete -> 294|. CR commits to firmware.
        self.command("VT100 left, insert, right, Delete and commit", LEFT * 2 + b"9" + RIGHT + DELETE)
        self.command(
            "LIST proves stored edit", b"LIST",
            lambda d: stored_line(d, 10, 42) and stored_line(d, 30, 294)
            and not stored_line(d, 30, 246),
        )
        self.command(
            "RUN proves edited program", b"RUN",
            lambda d: line(d, b"42") and line(d, b"294") and not line(d, b"246"),
        )
        self.command("clear volatile test program", b"NEW")
        self.command(
            "LIST proves NEW cleared program", b"LIST",
            lambda d: not stored_line(d, 10, 42) and not stored_line(d, 30, 294),
        )
        return [event["step"] for event in self.trace if event["direction"] == "TX"]


def _fixture() -> list[tuple[bytes, tuple[bytes, ...]]]:
    # Fixed report transcript, not a BASIC/editor simulation.
    return [
        (b"\r", (b"USB>\r\n*MCS-51(tm) BASIC V", b"1.4.beta4/RD2*\r\nREA", b"DY\r\n>")),
        (b"PRINT 2+3\r", (b"PRINT 2+3\r\n 5 \r\n>",)),
        (b"PRINT 123+456\r", (b"PRINT 123+456\r\n 579\r\n>",)),
        (b"PRINT 6109\x08\r", (b"PRINT 6109\x1b[D \r\n 610\r\n>",)),
        (b"PRINT 1337\x1b\x1bPRINT 2718\r", (b"PRINT 1337\x1b[", b"D\r\n 2718\r\n>")),
        (b"RAM\r", (b"RAM\r\n>",)),
        (b"NEW\r", (b"NEW\r\n>",)),
        (b"10 PRINT 42\r", (b"10 PRINT 42\r\n>",)),
        (b"30 PRINT 246\r", (b"30 PRINT 246\r\n>",)),
        (b"40 END\r", (b"40 END\r\n>",)),
        (b"LIST\r", (b"LIST\r\n10    PRINT 42\r\n30    PRINT 246\r\n40    END\r\n>",)),
        (b"RUN\r", (b"RUN\r\n 42\r\n 246\r\nREADY\r\n>",)),
        (b"30.\r", (b"30.\r\n>30    PRI", b"NT 246")),
        (b"\x1b[D\x1b[D9\x1b[C\x7f\r", (b"\x1b[D\x1b[D94\x1b[D\x1b[C \r\n>",)),
        (b"LIST\r", (b"LIST\r\n10 PRINT 42\r\n30 PRINT 294\r\n40 END\r\n>",)),
        (b"RUN\r", (b"RUN\r\n 42\r\n 294\r\nREADY\r\n>",)),
        (b"NEW\r", (b"NEW\r\n>",)),
        (b"LIST\r", (b"LIST\r\nREADY\r\n>",)),
    ]


class ScriptedReports:
    def __init__(self, exchanges: list[tuple[bytes, tuple[bytes, ...]]]) -> None:
        self.exchanges = list(exchanges)
        self.pending: list[bytes] = []
        self.writes: list[bytes] = []

    def write_report(self, report: bytes) -> None:
        if self.pending or not self.exchanges:
            raise AssertionError("unexpected or prematurely issued HID write")
        expected, replies = self.exchanges.pop(0)
        # Compare complete bytes without decoding the client's outgoing HID frame.
        if report != bytes((0, len(expected))) + expected.ljust(63, b"\0"):
            raise AssertionError(f"incorrect raw report: {report.hex()}")
        self.writes.append(report)
        self.pending.extend(encode(reply) for reply in replies)

    def read_report(self, timeout_ms: int) -> bytes | None:
        if self.pending:
            return self.pending.pop(0)
        time.sleep(timeout_ms / 1000)
        return None


class OfflineTests(unittest.TestCase):
    def test_complete_raw_exchange(self) -> None:
        fixture = _fixture()
        transport = ScriptedReports(fixture)
        trace: list[dict[str, str]] = []
        result = Acceptance(transport, 0.1, trace).run()
        self.assertEqual(len(result), len(fixture))
        self.assertFalse(transport.exchanges)
        self.assertFalse(transport.pending)
        self.assertIn("30. recalls stored line", result)
        self.assertIn("RUN proves edited program", result)
        self.assertEqual(len([r for r in trace if r["direction"] == "TX"]), len(fixture))

    def test_wrong_version_stops_after_cr(self) -> None:
        transport = ScriptedReports([(b"\r", (b"*MCS-BASIC-52 V1.31*\r\nREADY\r\n>",))])
        with self.assertRaisesRegex(AcceptanceError, "fresh beta4"):
            Acceptance(transport, 0.015, []).run()
        self.assertEqual(transport.writes, [encode(b"\r")])

    def test_failed_edit_stops_before_later_commands(self) -> None:
        fixture = _fixture()
        fixture[14] = (b"LIST\r", (b"LIST\r\n10 PRINT 42\r\n30 PRINT 246\r\n>",))
        transport = ScriptedReports(fixture)
        with self.assertRaisesRegex(AcceptanceError, "LIST proves stored edit"):
            Acceptance(transport, 0.015, []).run()
        self.assertEqual(len(transport.writes), 15)

    def test_echo_is_not_evidence(self) -> None:
        self.assertFalse(line(b"PRINT 2718\r\n> ", b"2718"))
        self.assertFalse(stored_line(b"30.\r\n> ", 30, 246))
        self.assertFalse(stored_line(b"30 PRINT 2469\r\n> ", 30, 246))
        self.assertFalse(has_version(BANNER + b"\r\n>"))
        self.assertFalse(has_version(b"USB>\r\nREADY\r\n>"))
        self.assertFalse(has_prompt(b"USB>"))
        self.assertFalse(has_prompt(b"\r\n?"))
        self.assertTrue(has_prompt(b"\r\n> "))

    def test_hid_serialization(self) -> None:
        full = bytes(range(63))
        self.assertEqual(len(encode(full)), 65)
        self.assertEqual(decode(encode(full)), full)
        self.assertEqual(decode(b"\x00\x00"), b"")
        with self.assertRaises(ValueError):
            encode(full + b"\0")
        for bad in (b"", b"\x00", b"\x01\x00", b"\x00\x40", b"\x00\x04x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decode(bad)


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--self-test", action="store_true", help="offline fixture/format tests (default)")
    mode.add_argument("--run", action="store_true", help="opt in to physical Windows HID")
    cli.add_argument("--expect-version", choices=(VERSION,), help="required with --run")
    cli.add_argument("--hid-path", help="explicit Windows HID interface path; never enumerated")
    cli.add_argument("--confirmed-fresh-boot", action="store_true", help="confirm board freshly reset and terminal closed")
    cli.add_argument("--allow-volatile-reset", action="store_true", help="permit clearing the test BASIC RAM program")
    cli.add_argument("--timeout", type=float, default=8.0, help="per-step wait (default 8 seconds)")
    cli.add_argument("--trace-json", type=Path, help="save TX/RX raw report hex to a new file with --run")
    args = cli.parse_args()
    if not args.run:
        if any((args.hid_path, args.expect_version, args.confirmed_fresh_boot,
                args.allow_volatile_reset, args.trace_json)):
            cli.error("physical options require --run; offline mode never opens HID")
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(OfflineTests)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if not all((args.hid_path, args.expect_version, args.confirmed_fresh_boot, args.allow_volatile_reset)):
        cli.error("--run requires --expect-version, --hid-path, --confirmed-fresh-boot, and --allow-volatile-reset")
    if not 0.1 <= args.timeout <= 120:
        cli.error("--timeout must be between 0.1 and 120 seconds")
    if os.name != "nt":
        cli.error("physical HID mode is Windows-only")
    if not args.hid_path.lower().startswith(HID_PREFIX):
        cli.error("--hid-path must be an Ai8051U Windows HID path with VID_34BF and PID_FF01")
    evidence: list[dict[str, str]] = []
    try:
        with contextlib.ExitStack() as stack:
            destination = stack.enter_context(args.trace_json.open("x", encoding="utf-8")) if args.trace_json else None
            verdict: dict[str, object] = {
                "expected_version": VERSION, "passed": False, "reports": evidence,
            }
            try:
                board = stack.enter_context(WinHID(args.hid_path))
                steps = Acceptance(board, args.timeout, evidence).run()
                verdict.update(passed=True, successful_steps=steps)
                print(f"PASS: {BANNER.decode()} / {len(steps)} verified raw HID steps")
                for step in steps:
                    print(f"  {step}")
                return 0
            except (AcceptanceError, OSError, ValueError) as error:
                verdict["error"] = str(error)
                print(f"FAIL: {error}", file=sys.stderr)
                return 1
            finally:
                if destination is not None:
                    json.dump(verdict, destination, indent=2)
                    destination.write("\n")
    except OSError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
