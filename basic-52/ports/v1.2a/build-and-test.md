# Ai8051U native BASIC-52 V1.2a: physical wall clock and XTAL

**Supported release:** from the BASIC-52 project root, run python -B build_verified.py --version 1.2a. Only release/basic52-v1.2a-clock-native-xtal.hex is eligible for flashing. The equivalent lower-level build and offline checks are:

    py -3 -B .\build_clock.py --native-xtal
    py -3 -B .\test_clock.py --native-xtal

File: out-clock-native-xtal\Ai8051U-BASIC52-v1.2a-USB-clock-native-xtal.hex
SHA-256: db43baf1118bb7742d83ebd376929ddd38d8c4dfee67f88c0caa61e28697545e

The actual SDK divider selects 40 MHz or fallback 20 MHz, and PRINT XTAL displays that nominal physical setting.
The V1.2a PETROM/old serial/PROM and timer timeout computations otherwise overflow at these frequencies.
The port pushes the original 6-byte BASIC literal, jumps from 163C to 165E before allocating duplicate argument-stack entries, and still calls original CXTAL/POPAS.
The legacy EPROM programming entry is disabled with a native error, old cold UART timing is skipped, and software cannot misrepresent the physical XTAL by assigning a fake value.
The independent hardware Timer0 wall clock is unchanged from the fallback described below.
Some BASIC programs using old PGM/PROG/FPROG or assigning XTAL must be adjusted; standard BASIC and USB HID continue normally.

## Historical-XTAL comparison (build-only, not a release)

This earlier derivative uses the historical virtual XTAL value 11,059,200 and is not a supported installation. The pre-clock ROM is kept only as the fixed .input file in build-inputs/. Its prior HEX is reconstructed in memory for the negative control; it is not shipped.

    py -3 -B .\build_clock.py
    py -3 -B .\test_clock.py

Build-only clock comparison: out-clock\Ai8051U-BASIC52-v1.2a-USB-clock.hex
SHA-256: 2c0e8e950f35ce7b95b34c98d5bcbb6cdf5f4af523b194bc88330f5ce11af577

The old clock masked ET0 while waiting for an input report, even with EA=1 and TR0=1. The native Ai8051U Timer0 mode 0 now auto-reloads every nominal 5 ms in both SDK and interpreter contexts, with its counter outside of both IRAM snapshots. Basic TIME access is atomic and CLOCK 0 freezes it. The existing USB C payload, PnP/HID identity, reset/bootloader, version banner and BASIC interpreter are unchanged. The old V1.2a virtual XTAL remains 11,059,200: feeding 40 MHz into legacy PROM-time math causes a 16-bit overflow and a corrupt cold prompt. The **hardware** Timer0 instead uses the previously checked SDK divider and either the 40 MHz BEE5 or 20 MHz DF73 reload, independent of that BASIC variable.

Direct XBY writes cannot reach the new reserved control pages, and MTOP cannot place the allocator there. This is not a memory-protected sandbox for arbitrary existing V1.2a machine-language code or other direct-memory facilities.

The instruction-level checks prove the original image misses all offered SDK-overlap IRQs, and the port reaches TIME 5 and 10 from 1,000 and 2,000 real ISR instruction executions at the blocked SDK entry. They also verify exact timing registers for both clock paths, 40 interrupt CPU/stack ownership combinations, TIME assignment/freeze, ordinary arithmetic, FOR/NEXT, LIST/RUN/NEW, and XRAM protection. The build and tests never enumerate USB or flash a device. The external physical confirmation is recorded independently in [clock-verification.md](../../clock-verification.md). The physical V1.2a acceptance returned XTAL=40000000, distinguishing the recommended native-XTAL image from the historical 11059200 variant; these are distinct firmware bytes, not different HEX formatting.
