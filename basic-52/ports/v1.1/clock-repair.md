# Ai8051U BASIC-52 V1.1 safety + wall clock

**Historical first clock patch, not a release.** This stage has a known XTAL cold-start failure. Do not flash it. Use [the final CLOCK/XTAL repair](clock-xtal.md) via python -B ../../build_verified.py --version 1.1.

Rebuild on Windows from this directory: `python -B build_clock_v11.py`.
It requires the pinned `build-safety` V1.1 HEX/BIN and existing official
ASEM-51 under `ports/tools`. The clock candidate is emitted only under
`build-clock`; the original and safety-only images are not replaced.

Output: `build-clock/ai8051u-basic52-v1.1-safety-clock.hex`  
SHA-256: `55c4453e7641e69020c99a4f2c23cd702655c2694b11e4d0b9461d622ac80e12`

The old USB wrappers disabled ET0 while the SDK waited for a report, so
the old BASIC clock missed host idle time. The old Intel Timer0 code also
used a different mode-0 timer layout and a manual TH0 preload. This version
uses the Ai8051U's hardware 16-bit auto-reload, 12T, a 5 ms interval, and
the SDK-selected nominal 40 or fallback 20 MHz oscillator divider. The
timer interrupt accesses only reserved XRAM, preserves its working
registers, and can run during BASIC or in a USB SDK call. The USB executable,
descriptors, ISR vector, page-zero copy and old safety gates are unchanged.
`TIME` now samples the shared time state and `TIME=...` resets its fraction;
the existing `ON TIME` comparison consumes a snapshot in BASIC context.
Setting BASIC's `XTAL` value does not change the physical timer rate.

Static Windows ASEM build and checks passed (firmware provenance, disjoint
regions, all three original SDK call destinations, clock mask/reload
bytes, original SDK identity and Intel HEX roundtrip). No board was
flashed or accessed in these build checks.

To accept on a physical board, enter `TIME=0`, then `CLOCK 1`. Run
`PRINT TIME` twice, separated by at least ten seconds with no input, and
compare the difference with host monotonic time. After `CLOCK 0`, two
more readings separated by an idle wait should match. Separately run
`PRINT 2+3`, an ordinary stored program, and the old blocked Timer2/EPROM
commands to check unrelated paths.
