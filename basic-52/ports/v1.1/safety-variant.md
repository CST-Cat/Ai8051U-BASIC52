# Ai8051U native BASIC-52 V1.1 safety variant

**Historical build-only intermediate. Its CLOCK still misses USB idle time. Do not flash it.** Use python -B ../../build_verified.py --version 1.1 from this directory; see [final repair](clock-xtal.md).

From the Windows port directory, run `python -B build_v11_safety.py`. It verifies the existing V1.1 HEX and BIN hashes and creates a separate candidate in `build-safety`. Pass `--rebuild-base` to rebuild the archived Intel V1.1 source with ASEM-51 into `build-safety/_baseline` first. Neither build path changes the original candidate under `build`.

- `PROG`, `FPROG`, `PGM`, and the legacy EPROM programming user entry are rejected before voltage, pulse or bus GPIO activity. The old hardware programming body is removed; the shared software FP zero and common ROM lookup error entry are preserved.
- Reads and writes of Intel 8052 `TIMER2`, `T2CON` and `RCAP2` report an error. The original boot write to address `C8h` is also removed; on Ai8051U that address is P5, not Intel `T2CON`.
- `TIME`, `CLOCK` and `ON TIME` use Timer0 and are not changed by the patch. Neither is the established USB HID implementation. `BAUD` does not change USB HID speed. External ROM persistence is not provided.
- `build-safety/verification.json` contains exact changes, SHA-256 and verification scope. It records static verification, not a flash or physical board test. This patch is not an I/O sandbox for deliberately invoked machine code or explicit device operations.
