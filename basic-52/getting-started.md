# BASIC-52: verified clock builds and usage

**硬件：STC Ai8051U-34K64。** Windows + Python 3 + 原厂 AiCube-ISP；一根 USB 数据线。

只使用下表四份已经真机验证过的 **CLOCK/TIME 修正版**。此前未修复的镜像在 USB 等待期间漏计 Timer0 中断，不是有效的发布版或恢复版。旧 HEX 不再存在于当前 Git 树；构建所需的历史字节仅保留为 [不可烧录的固定输入](build-inputs/input-provenance.md)。

## 1. 准备构建输入

在 Windows 的 PowerShell：

    git clone https://github.com/CST-Cat/Ai8051U-Interpreters.git
    cd Ai8051U-Interpreters/basic-52

安装 [ASEM-51 V1.3 Windows 版](https://plit.de/asem-51/)（[ZIP](https://plit.de/asem-51/asem5113.zip)，MD5 3747fd51813e7d88efd7258413807a40），解压使 ports/tools/asem5113/ASEMW.EXE 存在。按构建的 BASIC 版本取得对应的原始输入：

| 版本 | 合法获取原始输入并放置于此目录 |
|---|---|
| V1.1 | [D. Wulf 合并后的 Intel V1.1 代码](https://www.dos4ever.com/8031board/version_1p1_edited_assembler.asm) -> vendor/basic52-v1.1.asm；SHA-256 4e5e01daa533119f4f7d153cc65d08b6ebdd849285513c3e342823a30b0d4065 |
| V1.2a | 复用 build-inputs/ 中固定字节，不需要另下载旧 HEX |
| V1.31 | [原作者汇编](https://www.dos4ever.com/8031board/version_1p3_assembler.asm) -> ports/v1.31/upstream/basic52-v131.asm；[原始 HEX](https://www.dos4ever.com/8031board/version_1p3_hex.HEX) -> ports/v1.31/upstream/basic52-v131.hex；[扩展 ZIP](https://www.dos4ever.com/8031board/i2csfr.zip) -> ports/v1.31/upstream/i2csfr.zip。固定 SHA 见 build_v131.py |
| V1.4 beta4 | [AT89C51RD2 原始 HEX](https://www.efton.sk/basic/brd2.hex) -> ports/v1.4/upstream/brd2.hex；SHA-256 4cd732b4167fc4335dd854ae530e1392b3a22df49d13d8a9baa5a7f4b457b809 |

四个原始解释器/SDK 资料按各自授权使用。**上游 ROM 仅供构建，不可直接烧入 Ai8051U。**

## 2. 构建经过真机验证的发布镜像

    python -B build_verified.py

只构建一款：

    python -B build_verified.py --version 1.4

脚本按固定顺序重建、校验每一份 HEX 的历史真机 SHA-256，且仅将准确匹配的修复版收集到 release/。不访问 USB、不开烧录软件。所有其他构建中间产物都不是发布版。

| 版本 | 仅可使用的 release/ 文件 | SHA-256 |
|---|---|---|
| V1.1 | basic52-v1.1-clock-xtal.hex | 5b3438ad0f5979e32ff96a7d8dfd938f74d2e0a75978c0e71ab9b5c0416fe19c |
| V1.2a | basic52-v1.2a-clock-native-xtal.hex | db43baf1118bb7742d83ebd376929ddd38d8c4dfee67f88c0caa61e28697545e |
| V1.31 | basic52-v1.31-clock.hex | 9e86aa0413d7bde2f9feaf7ddb1fd548b8981fd73beb647bcfeb48e4853c83c7 |
| V1.4 beta4 | basic52-v1.4beta4-clock.hex | 34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb |

完整哈希、构建顺序与源路径见 [release-manifest.json](release-manifest.json)。只有这四份文件是受支持的固件；不要把旧 HEX 改名后使用。

## 3. 烧录与终端

使用 [STC 原厂 AiCube-ISP](https://www.stcai.com/)，选择 AI8051U-34K64、HID1 USB-Writer、8-Bit、40 MHz。保留厂商引导程序、1 KiB EEPROM，并确认不擦除 EEPROM。选择 release/ 中经上表 SHA-256 确认的修复版，再进行烧录；已安装者无需重复写入。

在 basic-52/ 目录：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\basic.ps1

对 V1.4 beta4，可用原生编辑器：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\basic.ps1 -NativeEditor

输入：

    NEW
    10 FOR I=1 TO 5
    20 PRINT I,I*I
    30 NEXT I
    40 END
    LIST
    RUN

输出平方 1、4、9、16、25。输入 NEW 可清空程序，输入 .exit 退出终端。V1.4 beta4 的行编辑、VT100 键和 SSH 说明见 [native-editor.md](native-editor.md)。旧版 EEPROM/IAP 与不兼容硬件命令按设计禁用。

## 4. 验证及版本技术说明

[四版本 CLOCK/TIME 真机验证](clock-verification.md)记录了每一版独立的实际计时修复，含原版负对照与 CLOCK 0 冻结测试。V1.4 beta4 修复版在此前的真实 USB 板验中通过 18/18 项；旧版本的计时缺陷不作为恢复方案。

- V1.1: [build-and-test](ports/v1.1/build-and-test.md) · [CLOCK/XTAL 最终修正](ports/v1.1/clock-xtal.md)
- V1.2a: [build-and-test](ports/v1.2a/build-and-test.md)
- V1.31: [build-and-test](ports/v1.31/build-and-test.md) · [CLOCK 修正](ports/v1.31/clock-repair.md)
- V1.4: [build-and-test](ports/v1.4/build-and-test.md) · [CLOCK 修正](ports/v1.4/clock-repair.md) · [HID 验收](ports/v1.4/hid-acceptance.md)

Credits: Intel MCS BASIC-52, [SuperBASIC52](https://github.com/sittisaks/superbasic52), [CH552/CH551 BASIC-52](https://github.com/mit41301/BASIC-52_CH552T_CH551G), and STC. Third-party components retain their original terms.

[Project navigation](../README.md).
