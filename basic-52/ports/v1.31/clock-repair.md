# V1.31 原生 CLOCK / TIME 修正版

原版 out/ 中的 pre-clock 镜像仅作为局部构建中间产物，禁止烧录。原版每次进入 USB SDK 都执行 `IE=0`，之后只开 EA 和 EUSB；因此板子停在 USB GET 等待用户输入期间，即使启用 `CLOCK 1` 也没有 ET0，不能把原 `TIME` 当成实际经过时间。原来的 ISR 使用 BASIC 固定 IRAM 47H–49H，不宜仅在 SDK 期间打开它。

在 basic-52/ 重新构建并校验：

    python -B build_verified.py --version 1.31

正式文件：release/basic52-v1.31-clock.hex，SHA-256 9e86aa0413d7bde2f9feaf7ddb1fd548b8981fd73beb647bcfeb48e4853c83c7。

- Timer0 IRQ 从 000BH 到 3C00H，以原生 8 位 MCS-51 指令更新独立 XRAM 7274H–7277H，保护中断现场，BASIC / SDK 两种 IRAM 所有权可共用。GET/PUT/READY 仅在 `CLOCK` 启用时开 ET0，原 USB 固件、ISR、描述符及数据区未修改。
- Ai8051U Timer0 用 12T、16 位自动重载、TM0PS=0，每秒 200 次；40 MHz 的 BEE5H、20 MHz 的 DF73H 对应理论取整误差约 −0.002% / +0.004%，不含板载时钟误差。冷启动读已有 SDK 分频以报告默认 XTAL 40 MHz 或 20 MHz。
- `TIME` 和 `ON TIME` 使用原子快照。`TIME=n` 同步更新整数秒并清除小数计数，仍以 16 位秒数循环。不要同时手工通过 `TIMER0`、`TCON`、`TMOD`、`IE` 等底层寄存器接管 Timer0，也不要通过 XBY 写入 USB/时钟保留 XRAM；这些操作会覆盖同一硬件或状态。
- 该构建过程不访问物理板；既有真实板验见 [clock-verification.md](../../clock-verification.md)，该版本独立真实经过 8.192368 秒、TIME 8.220 秒，冻结测试通过。

板验只使用 SHA 匹配的 CLOCK 修正版。确认 V1.31 横幅、PRINT、TIME=0、CLOCK 1 与 CLOCK 0；不得回退至原 pre-clock 图像。

计时器寄存器参考：[Ai8051U 数据手册](https://www.stcaimcu.com/data/download/Datasheet/AI8051U.pdf) 第 17 章 17.2.3、17.2.14；逻辑复用已在 V1.4 beta4 测过的原生 Timer0 方案，不把 V1.4 的硬件误差当作 V1.31 实测结果。
