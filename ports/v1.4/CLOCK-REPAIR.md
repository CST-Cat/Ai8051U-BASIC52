# V1.4beta4 native CLOCK / TIME repair

The physically verified base image in out is left intact. Rebuild the independent clock variant on Windows:

    python -B .\build_candidate.py --wall-clock

The output is out-clock\Ai8051U-BASIC52-v1.4beta4-USB-clock.hex, SHA-256
34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb.
Its original known SDK, HID transport, flash recovery, safety guards, Intel HEX checksum validation, port ABI and most interpreter commands are unchanged.

## What changed

The old clock counted only while BASIC owned IRAM and USB ET0 was masked, so idle time waiting on a USB report was absent from BASIC TIME. The clock IRQ is now independent of either IRAM owner. Its 000B vector jumps to 3C00, preserving ACC, PSW, DPS and DPTR0. The ISR only changes the volatile working registers it saves, the Timer0 event and reserved XRAM 7274–7276. It does not call the interpreter, reinterpret the wrong bank, or change its user variables behind the SDK. Clock enable is at 7277. The SDK enters with EUSB and EA as before; ET0 is additionally enabled only when CLOCK is active. Atomic BASIC read, assignment and comparison adapters keep original conversion to seconds, with TIME assignment clearing the fractional part.

Timer0 uses vendor mode 0 (16-bit automatic reload), 12T and TM0PS=0. At nominal 40 MHz the reload is BEE5; at the SDK's 20 MHz fallback it is DF73, approximately 5 ms per interrupt. The fractional register rolls at 200 interrupts, and seconds are 16-bit as in the original BASIC. No native RTC, OS clock or host timestamp is needed. Mode details: https://www.stcaimcu.com/data/download/Datasheet/AI8051U.pdf, chapter 17, sections 17.2.3 and 17.2.14.

## Acceptance

The instruction harness invokes the actual machine-code ISR in both the BASIC and blocked-USB execution contexts, without simulating an OS or claiming real board timing. The actual board check is to issue TIME=0 and CLOCK 1, read two separate PRINT TIME results at least 10 seconds apart while the board waits for HID input, and compare the result difference to a monotonic host timer. Then issue CLOCK 0 and confirm the same value remains after a further wait. Repeat the core RAW HID/VT100 acceptance afterward. Hardware oscillator accuracy is not assumed from offline tests.
