# Ai8051U Interpreters

Historical language interpreters running natively on STC Ai8051U-34K64 with USB HID, not host emulators. Each firmware image is separate and runs on the MCU.

- **BASIC-52:** V1.1, V1.2a, V1.31 and V1.4 beta4 (build and usage below).
- **[Classic C interpreters](c-interpreters/README.md):** Little C, 1978 tiny-c and ci0, with reproducible builds and real-board test reports.

## BASIC-52 快速开始 / Quick start (V1.4 beta4)

**硬件：STC Ai8051U-34K64。** Windows 11 + 原厂 AiCube-ISP + Python 3；一根支持数据的 USB 线。已经烧录时直接进入步骤 3，不需要重新烧录。

### 1. 构建 V1.4 时钟修正版

```powershell
git clone https://github.com/CST-Cat/Ai8051U-Interpreters.git Ai8051U-BASIC52
cd Ai8051U-BASIC52
New-Item -ItemType Directory -Force ports/v1.4/upstream,ports/tools/asem5113
Invoke-WebRequest 'https://www.efton.sk/basic/brd2.hex' -OutFile ports/v1.4/upstream/brd2.hex
Get-FileHash ports/v1.4/upstream/brd2.hex -Algorithm SHA256
```

原作者 HEX 的 SHA-256 必须是 `4cd732b4167fc4335dd854ae530e1392b3a22df49d13d8a9baa5a7f4b457b809`。**这是 AT89C51RD2 原件，不要直接烧入 Ai8051U。**

从 [ASEM-51 官方网站](https://plit.de/asem-51/) 获取 1.3 Windows 版（[ZIP](https://plit.de/asem-51/asem5113.zip)，MD5 `3747fd51813e7d88efd7258413807a40`），解压使 `ports/tools/asem5113/ASEMW.EXE` 存在。根目录 `build/basic_final.bin`、`build/hooks.ihx`、`build/usb_bridge.ihx` 是构建所需的已知基线。脚本会校验输入哈希，如不符直接停止。

```powershell
cd ports/v1.4
py -3 -B build_candidate.py --wall-clock
Get-FileHash out-clock/Ai8051U-BASIC52-v1.4beta4-USB-clock.hex
py -3 -B test_wall_clock.py
```

应得到 SHA-256 `34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb`。若输出不同，不要烧录。

### 2. 用 AiCube-ISP 烧录

- 从 [STC 官网](https://www.stcai.com/) 获取 AiCube-ISP；选择 AI8051U-34K64、HID1 USB-Writer。
- CPU 为 8-Bit、用户 IRC 40 MHz；不擦除系统引导程序、不改芯片保护位。
- 打开上一步生成的 `out-clock/Ai8051U-BASIC52-v1.4beta4-USB-clock.hex`，点击下载/编程。等官方工具成功后板子重新枚举为 USB HID。
- 以前烧录的 V1.2a 仍可用 [独立的原版恢复文件](build/basic_final.hex)。

### 3. 运行板上的 BASIC

回到克隆的仓库根目录：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\basic.ps1 -NativeEditor
```

预期看到 `*MCS-51(tm) BASIC V1.4.beta4/RD2*` 和 `READY`。解释器在 MCU 上运行；主机仅是 USB 文本终端。

```basic
NEW
10 FOR I=1 TO 5
20 PRINT I,I*I
30 NEXT I
40 END
LIST
RUN
```

应依次输出平方 1、4、9、16、25。最后输入 `NEW` 可以清空测试程序。

输入 `30.` 并回车召回已存储的第30行，可用左右方向键、插入、Backspace 和 Delete 编辑，再回车提交；输入 `.exit` 或 Ctrl-D 退出。Mac/Linux 用户可 SSH 到 Windows USB 主机，详见 [原生编辑终端](NATIVE-EDITOR.md)。普通 V1.1／V1.31 使用默认 `basic.ps1`，不带 NativeEditor 参数。

### 4. 其他版本

- V1.1: [安全重建与烧录](ports/v1.1/README-safety.md)。
- V1.31: [原版来源、重建与烧录](ports/v1.31/README.md)。原作者文件从文档中的链接分别取得；将根目录 build 中的基本镜像、hooks.ihx、usb_bridge.ihx、usb_bridge.map 复制到 ports/v1.31/inputs。
- V1.4: [完整移植说明](ports/v1.4/README.md)、[计时修正](ports/v1.4/CLOCK-REPAIR.md) 与 [原生 HID 真机验收](ports/v1.4/HID-ACCEPTANCE.md)。

注意：旧版 EPROM/IAP 烧写及不兼容的硬件寄存器命令有意禁用，普通 BASIC 程序无需调用它们。

**All four versions now have independent CLOCK/TIME repairs with real-board acceptance.** See [clock verification](CLOCK-VERIFICATION.md) for measured before/after errors, final firmware hashes, build commands and reproducible tests. Use the clock-fix builds rather than the previous original images for timekeeping.

## Native versions (real-board acceptance)

| Version | Build documentation | Verified hardware |
| --- | --- | --- |
| V1.1 | [port and safety build](ports/v1.1/README-safety.md) | Banner, PRINT, FOR/NEXT, LIST/RUN/NEW |
| V1.2a | [original release firmware](build/basic_final.hex) | Banner, arithmetic, programs, USB |
| V1.31 | [port](ports/v1.31/README.md) | Banner, arithmetic, arrays, branches/subroutines, LIST/RUN/NEW |
| V1.4 beta4 | [port](ports/v1.4/README.md), [clock repair](ports/v1.4/CLOCK-REPAIR.md) | 18 physical HID checks including numbered-line recall, native VT100 insertion and deletion; DATA/READ; CLOCK/TIME |

V1.4 clock variant is the latest tested board configuration. Its SHA-256 is `34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb`. Real timing: 11.352 seconds elapsed vs 11.380 seconds on the MCU, with CLOCK 0 freezing the value; repeat HID acceptance 18/18. The firmware preserves the factory ISP and disables incompatible legacy hardware-writing operations.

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
