# V1.1 clock + cold-start XTAL candidate

**Supported firmware:** run python -B ../../build_verified.py --version 1.1 from this directory. Select release/basic52-v1.1-clock-xtal.hex from the BASIC-52 project root, with the SHA below. All earlier stages are build-only.

Use `python -B build_clock_v11_xtal.py` on Windows to rebuild the preferred
candidate under `build-clock-xtal`. It rebuilds from the original, pinned
safety-only image and independently assembles `clock_v11.a51`.

HEX: `build-clock-xtal/ai8051u-basic52-v1.1-safety-clock-xtal.hex`  
SHA-256: `5b3438ad0f5979e32ff96a7d8dfd938f74d2e0a75978c0e71ab9b5c0416fe19c`

The first clock-only candidate under `build-clock` is preserved but has a
known, reproduced cold-start error and is not recommended. In Intel V1.1,
the XTAL initialization multiplies XTAL by 0.0041675 and tries to fit the
result in 16 bits for an external PROM timer. Modern nominal 40MHz and
20MHz give 166700 and 83350, neither of which fits. This candidate skips
the obsolete programming/legacy timer calculations and stores the one
floating-point value at original CXTAL. Only bytes 1647–164A differ from
the prior clock candidate; the USB bridge, clock implementation, and
original safety gates are unchanged.

Independent offline instruction regressions using the final HEX observed
the original V1.1 banner and READY without an error, `PRINT XTAL` as
40000000 and 20000000 for the corresponding divider, 5/10 seconds after
1000/2000 timer events while blocked on USB, and a frozen value after
`CLOCK 0`. These are not measurements of the board oscillator.
