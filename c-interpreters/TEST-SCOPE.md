# Qualification scope (actual board evidence)

## Little C (1989)

[Original Dr. Dobb's article](https://jacobfilipp.com/DrDobbs/articles/DDJ/1989/8908/8908d/8908d.htm) contains parser.c, littlec.c, lclib.c and a final demonstration listing. The six validated demo groups are contiguous slices covering the complete 2,219-character decoded listing (see upstream-demo-index.json). They ran on the real 8051, including interactive input. The later original-article teaching audit added four real-board groups for Examples 1–3: correct braceless negative diagnostic (Example 1), exactly 1000 hi lines (Example 2), original Example 3 global/local run plus an independently instrumented 99/100/17 observation. Complete original runnable demo and three teaching examples are covered, 29/29 groups. Explanatory type/prototype fragments and build-command listings are not standalone guest programs. This is not ISO C conformance. Braces are required in the historical grammar; the braceless branch is a diagnostic/behavior observation, not claimed supported syntax. Float, arrays/pointers/full libc and filesystem are outside this port.

## tiny-c (1977/1978)

Sources: [Tom Gibson's pinned repository](https://github.com/tgibson37/tiny-c/tree/862e37019eb29390f8dbb8927253080871f7d9f9), [owner manual](https://atariwiki.org/wiki/attach/C/tiny-c_manual.pdf), [1978 cassette inventory](https://www.sol20.org/tapes/tinyc/t.doc.txt), [archived original tape](https://www.sol20.org/tapes/tinyc/tinyc.zip). The native interpreter is a static source-mnemonic translation of historical 8080 assembly; no 8080 opcode decoder or host interpreter. The 2017 C clone and test.c/testFiles are a later implementation, not the historical 8080 suite.

- 34 core instruction-level and real-board cases completed on v0.2: historical manual examples, standard-library I/O, diagnostics and our additional regressions. The author's whileTest.tc printed 1 through 9.
- Figure 1-1 full guessing game: v0.1 real-board inputs 50, 25, 37, 27, 26 matched the manual session.
- Original 1978-11-02 cassette standard-library routines: v0.1 real-board calls to atoi/num, alpha, ceqn, index, move, countch, scann returned the expected values. Name conflicts with the board's fixed I/O wrappers were renamed in this local test.
- Chapter 4.2 Piranha Fish: v0.2 increased source RAM buffer from 4095 to 6143 bytes. The author's archive pf.tc ran with executable semantics intact (only whitespace/comments normalized), original pft and author's random library supplied separately. The author's input file ran five trips to completion on an actual board: all nine people across, 995 points. The entire normalized real-board transcript matched the 8051 instruction-level run.
- Later 2017 reference expected 970, not 995. This comparison is explicitly not marked passed. The historical 16-bit arithmetic explains the first divergence: seed 7 produces 49, 343, 2401, 16807 in both versions. Next product 117649 wraps signed 16-bit to -13423; abs gives 13423, random(0,1)=1 rather than 32-bit random(0,1)=0. The pierced canoe changes subsequent events. Do not switch the historical machine's word size to imitate a later implementation.

### Not yet covered

| Original manual section | Scope |
|---|---|
| 4.1 optional library | random tested as original function/game. Other complete original optional-library routines (hex and integer conversions and some pointer/string operations) not all verified. |
| 4.3 standard library/PPS | Original subset exercised. The full PPS editor/session and memory-map-specific machine call 11 are not claimed working; this port uses its own RAM source entry. Original disk/tape MC 3–6 explicitly report error. |
| 4.4 Morse generator | Original routine needs hardware-dependent monitor/device calls and bell timing; not supported/tested. |
| 4.5 tape-to-printer | Requires cassette input/printing device calls, unsupported. |
| 4.6 TV graphics/Meteor Shower | Requires original TV/graphics machine calls, unsupported. |
| 2017 author's test.c/testFiles | Separate later C implementation with additional extensions/dependencies; not claimed passed as a suite. |

## ci0

[Original archive and documentation](https://github.com/taisukef/ci0/tree/0e290e11e3613036bf85100a44b7be2071e6eb5c), [Minoru Hatada's educational project](http://shopping2.gmobb.jp/htdmnr/www08/lp2016/chap15/mc15.html). Eight upstream test files run as nine groups (compare uses -17 and 7). Six local groups test arithmetic, globals/control flow and errors. Four extra groups exactly match independent original desktop reference stdout: README code display, trace, Fibonacci argument 20 (board 11.160 seconds), and token flag. Total 19/19. Not all ISO C: arrays, floats, arbitrary pointers, files, structs, and full C runtime absent. Times are one actual board run, not a benchmark guarantee.

### Evidence

Reports give case names and actual pass/fail outcomes, not private raw logs/serials/network addresses or copyrighted original test source/expected output. Actual firmware and original input material remain on the local computer. The official programmer kept 1 KiB EEPROM and disabled erasure. Physical and instruction-level results are distinct.
