# Ai8051U 原生 BASIC-52 V1.31 + USB HID

这是独立的 **Ai8051U 原生 8 位 MCS-51 固件候选**，使用 Detlef Wulf / Hans-Jürgen Böhling 的 MCS-BASIC-52 V1.31。不是仿真器或虚拟机，也不更换此前已验证的 USB HID 桥接。旧 BASIC V1.2a 的源码、产物和终端均不变。

## 重建与产物

在 Windows 的 `D:\Ai8051U-Interpreters\basic-52\ports\v1.31` 执行：

```powershell
py -3 .\build_v131.py --reassemble-original
Get-FileHash .\out\Ai8051U-BASIC52-v1.31-USB.hex -Algorithm SHA256
```

`--reassemble-original` 使用同工程下 `..\tools\asem5113\ASEMW.EXE`，验证原始 `.asm` 与发布 `.hex` 在 0x0000–0x1FFF 的代码字节完全相同。省略该参数则用随附、固定 SHA-256 的上游 HEX 重建，无需汇编器。产物为 `out\Ai8051U-BASIC52-v1.31-USB.hex`，同名 BIN 供工具校验、JSON 含输入和输出哈希、地址表及验证范围。受保护 HEX 的 SHA-256：

```text
19db1785817400a85b2839edaa1f726307db7e2f8ff04f1f18bd53152a62de1e
```

## 移植和限制

- 本版原生入口 `0x038B`；发送、接收、状态分别 `0x075F`、`0x07A1`、`0x07D4`。保留旧的状态保存、USB 报文等待及 USB ISR，原 8052 串口自动波特率不再运行。解释器自己的低页查表移到 `0x5000`，避免与 USB 硬件向量 `0x00CB` 冲突。外部地址空间与代码空间彼此独立；不要用 `XBYTE` 改写 `0x7000–0x7FFF` 的桥接保留区。
- 无外部 EEPROM。`PROG`、`PGM`、`ERASE` 在写之前直接报 `EEPROM COMMAND NOT SUPPORTED`；不要把 `ROM`、`XFER` 当作持久化储存。8052 的 `TIMER2`、`T2CON`、`RCAP2` 读写同样受阻，避免把 Ai8051U 的 GPIO/其他 SFR 当成 8052 Timer2。`BAUD` 不控制 USB HID；仰赖原 8052 时钟和直址寄存器的例程未经移植验证。
- 原作者 I²C/SFR 扩展只附在 `upstream\i2csfr.zip`，**不在本 HEX 中，也未在 Ai8051U 硬件验证**。其 CODE 激活在 `0x2002`、`0x2048`、`0x2070`、`0x2078`，例程从 `0x2400` 起；默认 P1.5/SCL、P1.6/SDA。未来启用须确认 Ai 的引脚模式、外部上拉和 1T 时序，并限制写入芯片控制/USB 使用的 SFR。不要直接用 CH552 HEX 或把原扩展当成已板验版本。

## 最小板验（本次未执行）

如另行安排上板，先核上述 SHA，保留已验证的 V1.2a 固件作为回退；沿用现有 Ai8051U 8 位模式和 USB HID 配置，不替换系统引导。用原工程现有的 `basic.ps1`，按空格或回车，预期先见 `USB>`，随后应见 `*MCS-BASIC-52 V1.31*`、`READY` 和 `>`。执行 `PRINT 2+3`、`PRINT 123+456`，预期 5 和 579；再录入 `10 PRINT 42` 与 `20 END`，检查 `LIST`、`RUN`（42）、`NEW`。离线已验证固件的字节、合并映射及 USB 架构，以上实际枚举与命令交互未运行。

## 上游

- [Elektor 2001 原作者文章](https://www.elektormagazine.com/magazine/elektor-200102/16965)
- [Böhling 授权发布的原版汇编源码](https://www.dos4ever.com/8031board/version_1p3_assembler.asm)、[原版 HEX](https://www.dos4ever.com/8031board/version_1p3_hex.HEX)、[I²C/SFR 扩展 ZIP](https://www.dos4ever.com/8031board/i2csfr.zip)
- [相同扩展的可读镜像](https://github.com/f4goh/8052AH-BASIC/blob/main/asm/I2C-SFR.A51)

## 实板验收 (2026-12-23 16:56)
原厂 AiCube-ISP 实烧，真实 USB banner MCS-BASIC-52 V1.31 / READY。PRINT 2+3=5，7*8=56；FOR/NEXT、END、LIST、RUN、NEW 通过。ABS(-7)=7，INT(3.75)=3，SQR(81)=9，SIN(PI/2)=1，COS(0)=1，EXP(0)=1，LOG(1)=0。DIM、数组、赋值、GOSUB、RETURN、IF THEN 实板结果 12。最终 NEW/LIST 为空。不是全命令覆盖测试。
