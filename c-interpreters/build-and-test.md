# Classic C interpreters for STC Ai8051U

Three historical C dialect ports execute on an actual Ai8051U-34K64 (8-bit mode, 40 MHz). Windows HID transports input/output; the host does not interpret guest code. The three images are separate, not concurrent.

| Port | Installed program bytes | Real-board qualification |
|---|---:|---|
| Little C (Herbert Schildt, 1989) | 24,078 | 29/29 groups: 6 complete original demo partitions, 19 local groups, 4 original-article teaching-example groups |
| tiny-c (Gibson/Guthery) | 37,705 | v0.2: 34/34 core groups, complete Piranha Fish, and 3/3 additional manual groups; v0.1: manual guessing game and original cassette library |
| ci0 (Minoru Hatada, Taisuke Fukuno's 2019 fork) | see build manifest | 19/19: 9 executions of 8 upstream files, 6 local cases, 4 added exact-reference tests |

The per-project build-manifest.json documents verified HEX digests. test-scope.md identifies what was and was not tested. These are not exhaustive official language certifications.

## Rebuild

This directory contains original transformations and board/terminal adaptations. No original upstream interpreter listings, copyrighted games/demo source, proprietary STC SDK, derived firmware or raw device logs are redistributed. Acquire upstream separately for local study using the URLs and SHA-256 in source-manifest.json. Little C and ci0 do not have a clear original-source redistribution grant. Gibson's later C clone carries GPL-3.0; its historical assembly retains a 1977 copyright notice. The historical manual permits entering/storing/executing its listings, not republication.

From the repository root, enter c-interpreters/. Windows, Python 3, SDCC 4.6.0 (uCsim/s51), ASEM-51 (tiny-c), GCC (ci0 reference), legitimately obtained STC USB/HID library and headers. AI8051U_BASIC52 is the BASIC-52 SDK/support directory containing vendor/ and src/. It can point to the sibling basic-52/ after locally obtaining the required vendor files, or to an existing standalone SDK/support installation. Set absolute paths for your environment:

    $env:SDCC_BIN = '<path-to-sdcc-bin>'
    $env:AI8051U_BASIC52 = (Resolve-Path ../basic-52).Path # or an existing authorized SDK/support directory
    $env:ASEMW = '<path-to-ASEMW.EXE>'
    python -B fetch_sources.py all
    cd little-c
    python -B build.py
    python -B test_simulator.py
    cd ../tiny-c
    python -B build.py
    python -B verify.py
    python -B piranha_test.py
    cd ../ci0
    python -B build.py
    python -B verify.py
    python -B verify_readme.py

fetch_sources verifies every original file and refuses mismatches. It does not publish those inputs. To replicate one optional tiny-c core case, enter the original Figure 1-1 random function and global integer declarations from the owner manual into tiny-c/upstream/manual-figure-1-1-random.tc. Without this, the included core suite runs 33 groups rather than the historically verified 34. See source-manifest.json and test-scope.md. The supplemental manual-figures tests additionally require you to re-enter the Figure 4-1 listing (pages 4-3 and 4-4), and the `letter`, `morse`, `practice` functions plus `int SPEED` from Figure 4-2 (pages 4-32 and 4-33) into `tiny-c/upstream/figure-4-1-transcript.tc` and `tiny-c/upstream/figure-4-2-logic-transcript.tc` respectively; do not include the original hardware-specific bell/dot/dash/pause functions. The original manual scan is pinned in the source manifest. Run `python -B manual_figures_test.py` or, with the corresponding image resident and the sole HID device idle, `python -B manual_figures_test.py --physical` from `tiny-c/`. This tests character encoding and practice behavior over text only, not a physical buzzer or timing.

No automatic flashing. Select your locally built matching HEX in the genuine AiCube/STC tool, 8-bit mode, 40 MHz; retain 1 KiB EEPROM and verify erase off. One interpreter can be resident. Never blindly repeat a failed flash.

## Use

From the respective project directory and the appropriate installed firmware, run the matching Windows launcher (the same existing SSH/tmux session may be reused):

    powershell -NoProfile -ExecutionPolicy Bypass -File .\little_c.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File .\tiny_c_1978.ps1
    powershell -NoProfile -ExecutionPolicy Bypass -File .\ci0.ps1

Little C, at lc>:

    :new
    fact(int n){if(n<2){return 1;}return n*fact(n-1);}
    main(){print(fact(7));return 42;}
    :run

tiny-c, at tc>:

    pn 6*7
    :new
    +fact int n [if(n<2)return 1;return n*fact(n-1)]
    +main [pn fact 5]
    :run

ci0, at ci0>:

    .new
    int main() { putnum(6*7); return 42; }
    .run

Little C commands :new, :list, :run, :help; :quit exits the terminal. tiny-c commands :new, +source line, :list, :run, immediate statements; .exit on host. ci0 commands .new, .list, .run [arg], .code, .trace, .token, .help; .exit on host. Program source remains in volatile RAM.
 
[Project navigation](../README.md).

## Optional Native Clock Audit

The baseline language images expose no original wall-clock API. Independently timed optional diagnostic images preserve the original engine and report actual runtime CLKDIV and hardware Timer0 ticks during USB idle and interpreter computation. See [diagnostic build and measurement](clock-audit/diagnostic.md) and [sanitized measured results](clock-audit/clock-results.json). Baseline build manifests are unchanged.
