# V1.31 原生 CLOCK / TIME 修复候选

板验过的原版 `out\Ai8051U-BASIC52-v1.31-USB.hex` 保持原样。原版每次进入 USB SDK 都执行 `IE=0`，之后只开 EA 和 EUSB；因此板子停在 USB GET 等待用户输入期间，即使启用 `CLOCK 1` 也没有 ET0，不能把原 `TIME` 当成实际经过时间。原来的 ISR 使用 BASIC 固定 IRAM 47H–49H，不宜仅在 SDK 期间打开它。

在 Windows `D:\Ai8051U-Interpreters\basic-52\ports\v1.31` 重建独立候选：

```powershell
py -3 -B .\build_clock_v131.py
Get-FileHash .\out-clock\Ai8051U-BASIC52-v1.31-USB-clock.hex -Algorithm SHA256
```

候选 SHA-256：`9e86aa0413d7bde2f9feaf7ddb1fd548b8981fd73beb647bcfeb48e4853c83c7`。原版 SHA-256：`19db1785817400a85b2839edaa1f726307db7e2f8ff04f1f18bd53152a62de1e`。

- Timer0 IRQ 从 000BH 到 3C00H，以原生 8 位 MCS-51 指令更新独立 XRAM 7274H–7277H，保护中断现场，BASIC / SDK 两种 IRAM 所有权可共用。GET/PUT/READY 仅在 `CLOCK` 启用时开 ET0，原 USB 固件、ISR、描述符及数据区未修改。
- Ai8051U Timer0 用 12T、16 位自动重载、TM0PS=0，每秒 200 次；40 MHz 的 BEE5H、20 MHz 的 DF73H 对应理论取整误差约 −0.002% / +0.004%，不含板载时钟误差。冷启动读已有 SDK 分频以报告默认 XTAL 40 MHz 或 20 MHz。
- `TIME` 和 `ON TIME` 使用原子快照。`TIME=n` 同步更新整数秒并清除小数计数，仍以 16 位秒数循环。不要同时手工通过 `TIMER0`、`TCON`、`TMOD`、`IE` 等底层寄存器接管 Timer0，也不要通过 XBY 写入 USB/时钟保留 XRAM；这些操作会覆盖同一硬件或状态。
- 仅做了 Windows 原厂汇编、复现比对、机器字节及 Intel HEX 离线检查，无虚拟机、无板端访问。本候选不能当成已板验的版本。

另行真机验收：确认 V1.31 横幅及 `PRINT XTAL`；依次发 `TIME=0`、`CLOCK 1`，至少两次用宿主单调时钟隔 10 秒读取 `PRINT TIME`，中间不发 HID 字符；用 `CLOCK 0` 确认停止，再跑 PRINT、LIST/RUN/NEW。原版可保留用于比较和回退。

计时器寄存器参考：[Ai8051U 数据手册](https://www.stcaimcu.com/data/download/Datasheet/AI8051U.pdf) 第 17 章 17.2.3、17.2.14；逻辑复用已在 V1.4 beta4 测过的原生 Timer0 方案，不把 V1.4 的硬件误差当作 V1.31 实测结果。
