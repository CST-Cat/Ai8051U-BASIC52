# Ai8051U 原生 BASIC-52/RD2 V1.4.beta4 + USB HID

这是 Jan Waclawek 的 AT89C51RD2/ED2 **V1.4beta4** 原版解释器在 Ai8051U 原生 8 位 MCS‑51 上的独立移植候选，不是更换旧版横幅，也不是用电脑运行 BASIC。原版代码与硬件特定行为分开；复用旧工程实测过的 USB HID SDK 二进制和恢复入口。

## 重建

在本目录的 Windows PowerShell 执行：

    python -B .\build_candidate.py
    Get-FileHash .\out\Ai8051U-BASIC52-v1.4beta4-USB.hex -Algorithm SHA256
    python -B .\test_candidate.py .\out\Ai8051U-BASIC52-v1.4beta4-USB.hex
    python -B .\test_v14_hid.py --self-test

默认构建依赖本项目已有的原厂 Win32 ASEM-51，不启动设备、不修改任何烧录选项。不传 --integration 才会合成经过完整安全检查的候选。out 包含统一命名的 HEX、BIN、ASM 与 JSON；日志会校验上游/桥接哈希、断言位点、CPU 放置、USB ISR 与 Intel HEX 回读。使用约 41,631 字节 Flash，工程外的原始硬件和固件不改。

- HEX SHA‑256: d215ea22c8ba3951e607b59cd651e379fc9289968e41ffa3904f40eab6decdd9
- BIN SHA‑256: 65ef9c1d87217c59e09ef811e2e0f69fe8f895942a75eb0463c3a3e5286b2c6a
- 上游 brd2.hex SHA‑256: 4cd732b4167fc4335dd854ae530e1392b3a22df49d13d8a9baa5a7f4b457b809（**AT89 原件，不可直接用于 Ai8051U**）。

## 运行边界

- 老 V1.4beta4 的 49 个 DPS 站点经过逐字节处理；普通 DPTR0 保持 Ai8051U native 寄存器，逻辑备用指针交换到 XRAM 7360/7361。解释器低页表单独保真留在 5000，原 00CB 留给 USB ISR。上电仍由原 USB HID 的空格/回车入口切入。期待横幅 "*MCS-51(tm) BASIC V1.4.beta4/RD2*"。
- **SDK 与 BASIC 使用独立的全部 256 字节 IRAM 快照**：切换前关闭 EA，SDK 时不允许 Timer0 进入 BASIC ISR；回到 BASIC 时先屏蔽 USB IE2、恢复原 BASIC IRAM 与 IE。两边 DPTR0 的模式都明确初始化。SDK C 代码原样保留。
- CLOCK/TIME 走 Ai8051U Timer0 的 12T 路径。名义 XTAL 从已验证 SDK 的分频选择 40 MHz 或 20 MHz。名义单位非实测长期时钟精度。
- 不支持 AT89 flash/EEPROM 命令（PROG、FPROG、PGM 等）、ROM 持久化、任意机器 CALL、外部扩展、ONEX1/ONTIME/RETI、旧 TIMER2/XTAL 硬件设置。读写 XBY 等命令被限制在解释器 RAM；不包含可破坏桥接状态的直接 DBY/IE/PCON 写入。完整范围参见 safety-guard-review.md。
- 现有逐行终端不转发完整 VT100 编辑键；专用 test_v14_hid.py 可在另行进行真实板验时发送原始 HID 按键。参见 hid-acceptance.md。静态与指令级测试不等同物理枚举、Timer0 精度或全部语句验证。

## 上游与审计历史

- [原作者发布页](http://www.efton.sk/basic/index.htm)、[发布原件](http://www.efton.sk/basic/brd2.hex)、[变化说明](http://www.efton.sk/basic/changes_v_1_4.htm)。原作者只公布了这个变体的 HEX；不把 Intel V1.1 汇编当作 V1.4 源码。原件仍在 upstream 下，保留原作者标记和授权限制。
- port-audit.md、control-flow-review.md、port_plan.py 是移植前的审计或构建前置步骤，不是最终固件的当前状态；独立的原生构建文件为 build_candidate.py。

## 2026-12-23 实板最终验收
原版 beta4、时钟修正版分别由官方 AiCube-ISP 实烧，真实 USB 原始报文18/18步骤全过，含启动横幅、算术、行号召回、VT100 左右插入/删除、修改后 LIST 与 RUN=294，最终 NEW/LIST 为空。另实测三角/对数、DATA/READ=5、XTAL=40000000。真实墙钟差 11.352 秒时 TIME 增加 11.380 秒，误差 0.028 秒（约0.25%）；CLOCK 0 后 11.69 冻结。当前板载最终时钟修正版 34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb。两个原始报文证据见 v14-hid-acceptance.json 与 v14-clock-hid-acceptance.json。NativeEditor 经真实 SSH 实测编辑后 LIST/RUN=294；Mac 基本命令 basic 不变，可选 basic native 原生光标编辑。仅覆盖上述功能；AT89 专属 IAP/旧 EEPROM、危险 SFR 操作按设计禁用。
