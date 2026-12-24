# Ai8051U 原生 BASIC-52 V1.31 + USB HID

这是独立的 **Ai8051U 原生 8 位 MCS-51 固件候选**，使用 Detlef Wulf / Hans-Jürgen Böhling 的 MCS-BASIC-52 V1.31。不是仿真器或虚拟机，也不更换此前已验证的 USB HID 桥接。共用 USB 桥接；各版本独立构建。

## 正式版本

在 basic-52/ 目录执行：

    python -B build_verified.py --version 1.31

只烧录 release/basic52-v1.31-clock.hex，SHA-256 9e86aa0413d7bde2f9feaf7ddb1fd548b8981fd73beb647bcfeb48e4853c83c7。详见 [计时修正](clock-repair.md)。

历史构建步骤 build_v131.py --reassemble-original 使用 ASEM-51 验证原始 ASM 与 HEX 相同，只生成依赖的 pre-clock 产物。原 19db1785... HEX 存在已确认的 CLOCK 错误，不能安装或回退。其固定字节是构建输入，不是发布版。

## 移植和限制

- 本版原生入口 `0x038B`；发送、接收、状态分别 `0x075F`、`0x07A1`、`0x07D4`。保留旧的状态保存、USB 报文等待及 USB ISR，原 8052 串口自动波特率不再运行。解释器自己的低页查表移到 `0x5000`，避免与 USB 硬件向量 `0x00CB` 冲突。外部地址空间与代码空间彼此独立；不要用 `XBYTE` 改写 `0x7000–0x7FFF` 的桥接保留区。
- 无外部 EEPROM。`PROG`、`PGM`、`ERASE` 在写之前直接报 `EEPROM COMMAND NOT SUPPORTED`；不要把 `ROM`、`XFER` 当作持久化储存。8052 的 `TIMER2`、`T2CON`、`RCAP2` 读写同样受阻，避免把 Ai8051U 的 GPIO/其他 SFR 当成 8052 Timer2。`BAUD` 不控制 USB HID；仰赖原 8052 时钟和直址寄存器的例程未经移植验证。
- 原作者 I²C/SFR 扩展只附在 `upstream\i2csfr.zip`，**不在本 HEX 中，也未在 Ai8051U 硬件验证**。其 CODE 激活在 `0x2002`、`0x2048`、`0x2070`、`0x2078`，例程从 `0x2400` 起；默认 P1.5/SCL、P1.6/SDA。未来启用须确认 Ai 的引脚模式、外部上拉和 1T 时序，并限制写入芯片控制/USB 使用的 SFR。不要直接用 CH552 HEX 或把原扩展当成已板验版本。

## 实际板验方法

仅在允许使用的 CLOCK 修正版已安装时，使用 basic.ps1。可检查横幅、PRINT、FOR/NEXT、LIST/RUN/NEW，再检查 CLOCK/TIME 与真实经过时间和 CLOCK 0 冻结。[统一真机计时记录](../../clock-verification.md)已记录本版独立结果，不能将旧固件当作恢复版本。

## 上游

- [Elektor 2001 原作者文章](https://www.elektormagazine.com/magazine/elektor-200102/16965)
- [Böhling 授权发布的原版汇编源码](https://www.dos4ever.com/8031board/version_1p3_assembler.asm)、[原版 HEX](https://www.dos4ever.com/8031board/version_1p3_hex.HEX)、[I²C/SFR 扩展 ZIP](https://www.dos4ever.com/8031board/i2csfr.zip)
- [相同扩展的可读镜像](https://github.com/f4goh/8052AH-BASIC/blob/main/asm/I2C-SFR.A51)

## 历史功能验收（2026-12-23 16:56，pre-clock 原生移植）
原厂 AiCube-ISP 实烧，真实 USB banner MCS-BASIC-52 V1.31 / READY。PRINT 2+3=5，7*8=56；FOR/NEXT、END、LIST、RUN、NEW 通过。ABS(-7)=7，INT(3.75)=3，SQR(81)=9，SIN(PI/2)=1，COS(0)=1，EXP(0)=1，LOG(1)=0。DIM、数组、赋值、GOSUB、RETURN、IF THEN 实板结果 12。最终 NEW/LIST 为空。不是全命令覆盖测试。
 
后续 CLOCK 修正版的实际时钟与基础功能验收见 [clock-verification.md](../../clock-verification.md)，使用本页唯一支持的修正版。
