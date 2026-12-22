# Ai8051U BASIC-52

Native Intel MCS-51 BASIC V1.2a on STC Ai8051U-34K64, with USB HID console. Not an emulator.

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
