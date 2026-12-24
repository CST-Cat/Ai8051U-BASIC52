# Ai8051U Interpreters

Historical BASIC-52 and C dialect interpreters, running native 8-bit MCS-51 machine code on the STC Ai8051U-34K64. USB HID transports terminal I/O; Windows does not interpret the programs. Connect one USB data cable and install one interpreter at a time.

## Choose an interpreter

| Interpreter | Verified version / scope | Build and test guide |
|---|---|---|
| BASIC-52 | V1.1, native CLOCK / XTAL | [V1.1](basic-52/ports/v1.1/build-and-test.md) 路 [clock fix](basic-52/ports/v1.1/clock-xtal.md) |
| BASIC-52 | V1.2a, native CLOCK / XTAL | [V1.2a](basic-52/ports/v1.2a/build-and-test.md) |
| BASIC-52 | V1.31, CLOCK fix | [V1.31](basic-52/ports/v1.31/build-and-test.md) 路 [clock fix](basic-52/ports/v1.31/clock-repair.md) |
| BASIC-52 | V1.4 beta4, CLOCK fix and native editor | [V1.4](basic-52/ports/v1.4/build-and-test.md) 路 [clock fix](basic-52/ports/v1.4/clock-repair.md) |
| Little C | Herbert Schildt (1989), 29/29 test groups | [C build guide](c-interpreters/build-and-test.md) 路 [test report](c-interpreters/little-c/tests/results.json) |
| tiny-c | Gibson/Guthery (1978), 34/34 core + complete Piranha Fish + three manual groups on v0.2 | [C build guide](c-interpreters/build-and-test.md) 路 [test report](c-interpreters/tiny-c/tests/results.json) |
| ci0 | Hatada/Fukuno, 19/19 test groups | [C build guide](c-interpreters/build-and-test.md) 路 [test report](c-interpreters/ci0/tests/results.json) |

## Quick start

Clone into a new directory:

    git clone https://github.com/CST-Cat/Ai8051U-Interpreters.git
    cd Ai8051U-Interpreters

- **BASIC:** [Build and flash guide](basic-52/getting-started.md), [four verified release hashes](basic-52/release-manifest.json), [clock verification](basic-52/clock-verification.md), [native editor](basic-52/native-editor.md).
- **C:** [Build and launch instructions](c-interpreters/build-and-test.md), [qualification scope](c-interpreters/test-scope.md), [source provenance](c-interpreters/source-manifest.json).

To build only the four supported CLOCK-corrected BASIC releases (after obtaining the pinned original inputs):

    cd basic-52
    python -B build_verified.py
    cd ..

Only SHA-matched files under basic-52/release/ are BASIC installation targets. Pre-clock ROM bytes are build-only inputs with no flashable extension; outdated HEX/BIN releases are absent from the current tree. Do not flash intermediate images.

With the corresponding firmware already running, launch the Windows HID console from the repository root:

    powershell -NoProfile -ExecutionPolicy Bypass -File .\basic-52\basic.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File .\c-interpreters\little-c\little_c.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File .\c-interpreters\tiny-c\tiny_c_1978.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File .\c-interpreters\ci0\ci0.ps1

Use the official AiCube-ISP with AI8051U-34K64, HID1 USB-Writer, 8-bit mode, nominal 40 MHz. Verify the intended image SHA-256 and preserve the factory ISP and 1 KiB EEPROM without erasing it. Never flash an upstream historical ROM directly.

## Repository layout

    basic-52/         BASIC-52 firmware ports, bridge and verification
    c-interpreters/   Little C, tiny-c and ci0 ports and verification

Each guide records the pinned original source inputs, build commands, output SHA-256 and real-hardware test scope. Original interpreter listings and vendor tools that require separate rights are obtained separately; no comprehensive ISO C or BASIC certification is claimed. Existing standalone Windows project paths can remain in place.
