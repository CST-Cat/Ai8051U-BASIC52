# Real-board CLOCK/TIME regression (2026-12-23)

Four native firmware versions were flashed sequentially on the same Ai8051U-34K64, 8-bit, nominal 40 MHz, with the official AiCube-ISP. Windows native USB HID test sets TIME=0, CLOCK 1, reads PRINT TIME twice with an idle interval, then confirms CLOCK 0 freezes.

| Firmware | Old host interval (s) | Old TIME delta (s) | Fixed host interval (s) | Fixed TIME delta (s) | Fixed error | Freeze |
|---|---:|---:|---:|---:|---:|---|
| V1.1 | 8.216187 | 0.090 | 8.192266 | 8.225 | +0.3996% | PASS |
| V1.2a | 8.216268 | 0.090 | 8.192516 | 8.225 | +0.3965% | PASS |
| V1.31 | 8.216402 | 0.125 | 8.192368 | 8.220 | +0.3373% | PASS |
| V1.4 beta4 | 10.391 | 0.105 | 8.192497 | 8.225 | +0.3967% | PASS |

Root cause: original USB hooks masked Timer0 while waiting in SDK. Fixed native ISR uses separate XRAM outside both IRAM contexts. V1.1/V1.2a also skip obsolete EPROM timer math that overflowed at 40MHz. No host time is injected.

Final real-board images:
- V1.1: 5b3438ad0f5979e32ff96a7d8dfd938f74d2e0a75978c0e71ab9b5c0416fe19c
- V1.2a: db43baf1118bb7742d83ebd376929ddd38d8c4dfee67f88c0caa61e28697545e
- V1.31: 9e86aa0413d7bde2f9feaf7ddb1fd548b8981fd73beb647bcfeb48e4853c83c7
- V1.4 beta4: 34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb

Only the four images listed in [release-manifest.json](release-manifest.json) are eligible to install. Run python -B build_verified.py from basic-52/; old HEX, ROM inputs and all other intermediate outputs are prohibited for flashing.

The V1.2a historical 2c0e8e95... clock-only build reports virtual XTAL=11059200. The recorded real-board V1.2a test returned XTAL=40000000, matching the recommended db43baf... native-XTAL build. These are distinct byte images, not different HEX encodings.

Rebuild: [V1.1](ports/v1.1/clock-xtal.md), [V1.2a](ports/v1.2a/build-and-test.md), [V1.31](ports/v1.31/clock-repair.md), [V1.4](ports/v1.4/clock-repair.md). Test: src/test_clock_hardware.py (defaults to offline parser), ports/test_clock_variants.py (instruction-level). Raw numeric test output in ports/v1.4/clock-before-*.json and clock-after-*.json.

Fixed V1.1, V1.2a, V1.4 also passed real XTAL, math, DIM/array, FOR/NEXT, IF THEN, GOSUB/RETURN, LIST/RUN/NEW. V1.31 fixed version passed actual clock/freeze/PRINT and independent instruction-level program regression. Not exhaustive coverage of all commands; unsupported legacy hardware operations intentionally remain disabled. The V1.4 clock image was restored at the end of that historical test session (this is not a statement of the board’s current firmware).
