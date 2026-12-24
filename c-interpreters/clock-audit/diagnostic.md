# Native clock audit for the three C interpreters

None of the historical guest implementations ported here exposes a standard wall-clock API: Little C (1989) has five text I/O library calls, ci0 has `putstr` and `putnum`, and the 1978 assembly tiny-c machine calls are numbered 1–14 without a clock or sleep call. Later C versions of tiny-c include MC102 sleep and MC110 cdate; these are not in the historical engine. The historical Morse example's text adapter is not a physical Morse timing test.

## Optional diagnostic image, separate from the baseline

The verified baseline SHA-256 values remain in each original build manifest. This optional image retains the interpreter engine object and adds a monitor to the USB transport. It does **not** add a guest function or claim the untouched baseline has been directly measured.

`clock_diag.h` starts native STC Timer0 after USB enumeration (16-bit auto-reload, /12T, 5 ms nominal interrupt tick). The ISR preserves accumulator, PSW, DPS and DPTR, increments independent XRAM ticks, and does not stop while guest programs execute or the USB terminal waits. The reserved zero-length HID report with magic `CLK1` requests a sample: actual CLKDIV, initial divider, tick count, period, IE/TCON/AUXR/TMOD. It is not interpreted as guest text.

The original USB initialization has a 20 MHz fallback, so the ISP 40 MHz option is insufficient to prove runtime speed. The host uses independent Windows QPC through `perf_counter_ns()`, midpoint of request/response, and a 5.25 s idle interval followed by actual interpreter work. All three diagnostic versions reported CLKDIV 1, enabled Timer0 interrupts and passed the ±1% elapsed-time criterion in both phases. See `clock-results.json` for original and diagnostic SHA-256, raw-count-derived timings, estimated CPU frequency and measured error; no device serial, private paths, upstream source, OEM SDK or firmware are included. The 20 MHz fallback is accounted for in timer reload calculation; it was not forced on the physical board.

## Build and measure

First rebuild each baseline, as described in ../build-and-test.md, with legitimate upstream and vendor inputs obtained locally. Set SDCC_BIN, AI8051U_BASIC52 and ASEMW as there. Windows/Python:

```powershell
cd c-interpreters/clock-audit
python -B build.py
```

The builder relinks the unchanged baseline guest object with the diagnostic USB bridge and, for tiny-c, regenerates native addresses. It writes separate `out/<tiny|little|ci0>/out/ClockAudit.hex` files, never overwrites baseline images, checks baseline and diagnostic hashes against the published evidence, and refuses a mismatch. Only flash the image whose hash matches the report, using the genuine vendor tool, 8-bit mode, 40 MHz, original 1 KiB EEPROM size, erase option off. No flash automation is provided in this repository.

On the Windows machine holding the sole HID target, with the chosen matching image installed:

```powershell
python -B clock_test.py tiny
# Or choose little / ci0 when the corresponding diagnostic image is resident.
```

The tool queries the target without modifying EEPROM, exercises real guest code, and records all timing samples in the corresponding ignored output directory. Leave the device connected; choose the correct interpreter. The actual diagnostic tests used a 12,000-iteration loop in Little C and tiny-c, and the unchanged upstream Fibonacci 20 in ci0.

Full existing language acceptance was rerun on the diagnostic images: Little C 29/29 (including all original article examples), ci0 19/19 (including exact upstream diagnostic output), tiny-c 34/34 core groups, 3/3 supplemental original-manual groups, and complete Piranha with expected score 995. These results establish observed compatibility, not exhaustive language certification.
