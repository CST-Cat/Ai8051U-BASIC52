# Ai8051U native BASIC-52 V1.1

**Only release/basic52-v1.1-clock-xtal.hex is supported for flashing.** From basic-52/, run:

    python -B build_verified.py --version 1.1

See [final CLOCK/XTAL repair](clock-xtal.md) and [SHA-256 manifest](../../release-manifest.json). The original and safety-only stages below are retained solely for reproducible assembly and are not valid installations.

This separately built image contains the original Intel BASIC-52 V1.1 interpreter
from vendor/basic52-v1.1.asm (D. Wulf's single-file source rendition). Its serial
console is adapted to the USB HID bridge already proved with V1.2a. The interpreter
runs as native 8-bit MCS-51 machine code.

## Historical ROM assembly (build-only, not a release)

From this directory, with Python 3.9 or later:

    python build_v11.py

The script assembles the original source with the sibling ASEM-51 V1.3 Win32 tool,
then merges the pinned V1.2a bridge/hook artifacts with the V1.1 ROM. It does not
modify the upstream source or V1.2a firmware. See build/verification.json for
input SHA-256 values, the independently assembled ROM map, and byte-level changes.

Build-only output (CLOCK is not corrected):

- build/ai8051u-basic52-v1.1.hex
- build/ai8051u-basic52-v1.1.bin

The generated HEX SHA-256 is
df5e7dfecfa11f72b4a733911736a0baf796f4204fb8ddbdb61adf9764211e27.

## What was checked

ASEM build without errors; ROM/listing addresses; expected bytes before each
patch; section separation; preserved V1.1 page-zero tables under the USB vector;
known-good USB bridge identity; address bounds and Intel HEX round trip.

No flashing, serial interaction, or physical board check is performed by the
build. For physical acceptance use the existing Ai8051U-34K64 8-bit/40 MHz USB HID
setup, verify the V1.1 banner and READY, then PRINT 2+3, a short program, LIST,
RUN and NEW. Intel 8052 timer controls, direct UART use, line printer and
external EPROM programming are not validated on this port.
