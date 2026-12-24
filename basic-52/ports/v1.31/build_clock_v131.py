#!/usr/bin/env python3
"""Build isolated CLOCK-corrected Ai8051U BASIC V1.31 (no hardware I/O)."""
from __future__ import annotations

import json
from pathlib import Path

import build_v131 as b

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out-clock"
STEM = "Ai8051U-BASIC52-v1.31-USB-clock"
BASE = ROOT / "out" / "Ai8051U-BASIC52-v1.31-USB.hex"
BASE_HASH = "19db1785817400a85b2839edaa1f726307db7e2f8ff04f1f18bd53152a62de1e"
SOURCE = ROOT / "wall_v131.a51"
PATCHES = (
    (0x000B, "c0d020", "023c00", "independent Timer0 interrupt vector"),
    (0x0391, "758854", "758844", "cold start leaves Timer0 off"),
    (0x07E3, "e548a949", "023da000", "ON TIME compares an atomic shared snapshot"),
    (0x08D1, "a2afc2af8b48894975470092af22", "023d600000000000000000000000", "TIME assignment writes the clock page"),
    (0x1657, "9017ec", "1234a0", "nominal XTAL reflects the selected USB SDK divider"),
    (0x1729, "a2afc2afc047aa48e54992af", "023d40000000000000000000", "TIME expression reads the clock page"),
    (0x191A, "c2a9c22e", "023c6000", "CLOCK uses native Ai8051U Timer0 configuration"),
    (0x3014, "02038b", "023400", "initialize reserved clock state after the old native SDK handoff"),
    (0x314F, "d2af12833cc2af", "02344000000000", "PUT SDK entry gets conditional ET0"),
    (0x324A, "d2af128314c2af", "02346000000000", "GET SDK wait gets conditional ET0"),
    (0x334A, "d2af1282ecc2af", "02348000000000", "READY SDK entry gets conditional ET0"),
)
HOOKS = (
    (0x3440, 0x833C, 0x3156),
    (0x3460, 0x8314, 0x3251),
    (0x3480, 0x82EC, 0x3351),
)
ASSEMBLY_SYMBOLS = {
    "BOOT_CLOCK": 0x3400, "PUT_CLOCK_GATE": 0x3440,
    "GET_CLOCK_GATE": 0x3460, "READY_CLOCK_GATE": 0x3480,
    "NATIVE_XTAL_DEFAULT": 0x34A0, "XTAL_40_BCD": 0x34C0, "XTAL_20_BCD": 0x34C6,
    "WALL_T0": 0x3C00, "WALL_CLOCK_CONTROL": 0x3C60, "WALL_SNAPSHOT": 0x3D00,
    "WALL_BASIC_TIME_READ": 0x3D40, "WALL_BASIC_TIME_WRITE": 0x3D60,
    "WALL_BASIC_TIME_COMPARE": 0x3DA0,
}


def source_image():
    for path, digest in b.PINNED.items():
        b.require(b.sha(path.read_bytes()) == digest, f"pinned input changed: {path}")
    b.require(b.sha(BASE.read_bytes()) == BASE_HASH, "previous hardware base image SHA-256 mismatch")
    original, _, _ = b.base_port(False)
    recorded = b.read_hex(BASE)
    b.require(b.dump(original, 0, 0x10000) == b.dump(recorded, 0, 0x10000),
              "rebuilt baseline is not byte-identical to the hardware-verified image")
    return original


def assert_bytes(mem, start, expected):
    b.require(b.dump(mem, start, start + len(expected)) == expected, f"wrong bytes at {start:04X}")


def verify(base, addon, candidate, symbols):
    b.require(all(symbols.get(name) == address for name, address in ASSEMBLY_SYMBOLS.items()),
              "non-reproducible layout of assembled clock routines")
    b.require(all(0x3400 <= a < 0x3500 or 0x3C00 <= a < 0x3E00 for a in addon),
              "clock code escaped reviewed free regions")
    b.require(not set(addon) & set(base), "new clock code overlaps the existing image")
    permitted = set(addon)
    for start, old, new, _ in PATCHES:
        assert_bytes(base, start, bytes.fromhex(old))
        assert_bytes(candidate, start, bytes.fromhex(new))
        permitted.update(range(start, start + len(bytes.fromhex(new))))
    changes = {a for a in base.keys() | candidate.keys() if base.get(a, 255) != candidate.get(a, 255)}
    b.require(changes <= permitted, "unexpected change outside clock addresses")
    for at, dest, resume in HOOKS:
        # Gate only adds ET0 if active, enables EA with the unchanged EUSB path,
        # calls the identical SDK function, then disables EA before legacy teardown.
        assert_bytes(candidate, at, bytes.fromhex("907277e06002d2a9d2af")
                     + b.jump(dest, 0x12) + bytes.fromhex("c2af") + b.jump(resume))
    for at, known in (
        (0x0050, b.dump(base, 0x0050, 0x0100)),
        (0x00CB, b.jump(0x8524)),
        (0x1FD3, b"*MCS-BASIC-52 V1.31*"),
        (0x5000, b.dump(base, 0x5000, 0x5100)),
        (0x5180, b.dump(base, 0x5180, 0x5200)),
        (0x8000, b.dump(base, 0x8000, 0x10000)),
        (0x34C0, bytes.fromhex("880000000040880000000020")),
        (0x3C00, bytes.fromhex("c0e0c0d0c0e375e300c082c083c28d907277e0")),
        (symbols["WALL_T0_DONE"], bytes.fromhex("d083d082d0e3d0d0d0e032")),
        (symbols["WALL_CLOCK_40M"], bytes.fromhex("758ae5758cbe")),
        (symbols["WALL_CLOCK_START"], bytes.fromhex("d22ed0bad083d082d0d0d0e0d0a843a882d28c22")),
        (symbols["WALL_CLOCK_OFF"], bytes.fromhex("d0bad083d082d0d0d0e0d0a8c2a922")),
    ):
        assert_bytes(candidate, at, known)
    for hz, reload in ((40_000_000, 0xBEE5), (20_000_000, 0xDF73)):
        divisor = 12 * 200 * (65536 - reload)
        b.require(abs(hz / divisor - 1) < 0.00005, "clock reload rounding exceeds 0.005%")
    return changes


def main():
    old = source_image()
    OUT.mkdir(exist_ok=True)
    assembled, symbols = b.run_asem(SOURCE, OUT / "wall-v131-addition.hex")
    final = old.copy()
    b.append(final, assembled, "standalone clock code")
    for addr, prior, patched, reason in PATCHES:
        b.patch(final, addr, prior, patched)
    changed = verify(old, assembled, final, symbols)
    hex_path = OUT / (STEM + ".hex")
    bin_path = OUT / (STEM + ".bin")
    b.write_hex(final, hex_path)
    payload = b.dump(final, 0, max(final) + 1)
    bin_path.write_bytes(payload)
    assert_bytes(b.read_hex(hex_path), 0, payload)
    b.require(b.sha(BASE.read_bytes()) == BASE_HASH, "original board-tested image was modified")
    report = {
        "version": "MCS-BASIC-52 V1.31",
        "base_image_sha256": BASE_HASH,
        "clock_source_sha256": b.sha(SOURCE.read_bytes()),
        "hex_sha256": b.sha(hex_path.read_bytes()),
        "bin_sha256": b.sha(payload),
        "timer0_isr": "000B -> 3C00",
        "reserved_xram": "7272, 7274..7277",
        "timer": "12T mode0 16-bit auto reload, TM0PS=0; 200 Hz; BEE5/DF73 at 40/20 MHz",
        "xtal": "native SDK nominal 40/20 MHz default",
        "usb_ihex_payload": "unchanged",
        "changed_nonpadding_bytes": len(changed),
        "patches": [{"addr": f"{a:04X}", "before": v, "after": n, "reason": t}
                    for a, v, n, t in PATCHES],
        "validation": "Assembler, pinned original image, exact patch signatures and ABI, "
                      "timer-divider arithmetic, Intel HEX checksums and roundtrip; no board/HID/flash.",
    }
    raw = json.dumps(report, indent=2) + "\n"
    (OUT / (STEM + ".json")).write_text(raw, encoding="ascii")
    print(raw, end="")


if __name__ == "__main__":
    main()
