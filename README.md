# Ai8051U BASIC-52

Native MCS-51 BASIC on STC Ai8051U-34K64 with USB HID. This is firmware running on the MCU, not a host emulator.

## Native versions (real-board acceptance)

| Version | Build documentation | Verified hardware |
| --- | --- | --- |
| V1.1 | [port and safety build](ports/v1.1/README-safety.md) | Banner, PRINT, FOR/NEXT, LIST/RUN/NEW |
| V1.2a | [original release firmware](build/basic_final.hex) | Banner, arithmetic, programs, USB |
| V1.31 | [port](ports/v1.31/README.md) | Banner, arithmetic, arrays, branches/subroutines, LIST/RUN/NEW |
| V1.4 beta4 | [port](ports/v1.4/README.md), [clock repair](ports/v1.4/CLOCK-REPAIR.md) | 18 physical HID checks including numbered-line recall, native VT100 insertion and deletion; DATA/READ; CLOCK/TIME |

V1.4 clock variant is the latest tested board configuration. Its SHA-256 is \`34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb\`. Real timing: 11.352 seconds elapsed vs 11.380 seconds on the MCU, with CLOCK 0 freezing the value; repeat HID acceptance 18/18. The firmware preserves the factory ISP and disables incompatible legacy hardware-writing operations.

See [native editor](NATIVE-EDITOR.md) for the optional Windows/SSH VT100 mode. Old default console remains compatible.

This public update contains the port/build code, test harnesses, acceptance records and original-source acquisition references. Third-party binaries, vendor tools, original ROMs and private raw device logs are deliberately not republished; obtain original inputs from their respective authors and verify the pinned hashes before rebuilding.

## Usage

Use the official [AiCube-ISP](https://www.stcai.com/) to flash [basic_final.hex](build/basic_final.hex) in 8-Bit mode, user IRC 40 MHz, USB HID interface. Preserve the system bootloader.

On Windows with Python 3, from this directory:

    powershell -NoProfile -ExecutionPolicy Bypass -File .\basic.ps1

Enter BASIC commands:

    PRINT 2+3
    PRINT 7*8
    10 PRINT 42
    20 END
    LIST
    RUN
    NEW

Exit the console using .exit. The interpreter runs on the actual MCU; the Python script only performs USB HID I/O.

## Verification

Real Ai8051U-34K64 board: USB enumeration, automatic ISP entry, programming, BASIC READY, both arithmetic examples, LIST, RUN, NEW, and remote SSH interactive use passed. PRINT 123+456 returned 579.

SHA-256 of final HEX: 2d1767c8739bfa5cd7b0d88f6aac71858e3ce24ae01cbed5d110b218c95b0d74

## Reproduce the final firmware

From the included merged baseline:

    python src/patch_wait.py
    python src/patch_iram.py
    python src/patch_final.py

The USB report completion wait, external ROM header bypass, and foreground ICLR RETI-to-RET correction resolve the actual startup failures. Source code for the bridge, hooks and merge is included. Full compilation also requires SDCC, the original BASIC V1.2a HEX from the [8031 board project](https://www.dos4ever.com/8031board/8031board.html), and the [official STC USB SDK](https://www.stcai.com/khs), obtained separately. Legacy EPROM operations and hardware timing peripherals are not validated on this target.

Credits: Intel MCS BASIC-52, [SuperBASIC52](https://github.com/sittisaks/superbasic52), [CH552/CH551 BASIC-52](https://github.com/mit41301/BASIC-52_CH552T_CH551G), and STC. Third-party components retain their original terms.
