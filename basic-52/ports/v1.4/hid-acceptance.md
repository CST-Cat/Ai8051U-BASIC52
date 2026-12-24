# Ai8051U 原生 BASIC-52 V1.4 beta4 USB HID 验收

在 Windows `D:\Ai8051U-Interpreters\basic-52\ports\v1.4` 运行。该工具独立于原 `win_basic.py` 和 `basic.ps1`，不需第三方 Python 包。

## 默认离线，不打开 HID

```powershell
py -3 -B .\test_v14_hid.py
```

检查固定 USB 报文样本、真实命令应发出的控制字节、报文格式、分片解析、版本不符即停、编辑结果不符即停。样本不会运行解释器或模拟编辑器；这不能替代真机验收。

## 仅用于已刷好 V1.4 beta4 的真机

在获得上板授权、确认已刷入 Ai8051U 的 **V1.4 beta4 CLOCK 修正版（release/basic52-v1.4beta4-clock.hex，SHA-256 34b87aa60d67f61b7a82f3c544f6c10ab6fa9198da5cdca346d3de2c751858eb）**、板子刚复位、关闭原终端且无需保留当前 BASIC RAM 程序后运行。工具不会启动 ISP、烧录、复位或切换固件，不应拿现有 V1.31 来试。工作模式下首次只发送一个 CR 作为已复位板子的握手；必须在物理 HID 返回中见到原版完整横幅 `*MCS-51(tm) BASIC V1.4.beta4/RD2*`、`READY` 和提示符，才输入 BASIC 命令。横幅不匹配或没收到会停，不发送测试命令。

当只连接了一块目标板时，可以按现有终端相同的规则取路径，再传给验收工具；若有多块，不要使用第一块，先确认目标设备：

```powershell
$id = @(Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*')
if ($id.Count -ne 1) { throw '应只连接一块待验收 Ai8051U' }
$hidPath = '\\?\' + ($id[0].InstanceId -replace '\\','#') + '#{4d1e55b2-f16f-11cf-88cb-001111000030}'
py -3 -B .\test_v14_hid.py --run --expect-version v1.4beta4 --hid-path $hidPath `
  --confirmed-fresh-boot --allow-volatile-reset --trace-json .\v14-hid-acceptance.json
```

`--trace-json` 可省略；使用时必须指定新文件，不会覆盖旧日志。它记录每一步主机发出和真机回传的原始报文。正常结束会清除 RAM 测试程序；某步失败会立即停下，保留当时的易失状态供诊断。不会发送 PROG/FPROG/PGM/ERASE、CALL、ROM 或 SFR 写操作。

板验断言包括简单计算、行号程序与 LIST/RUN/NEW、原始 BS 和双 ESC、`30.` 召回已经保存的 `30 PRINT 246`。随后直接发送 `1B 5B 44 1B 5B 44 39 1B 5B 43 7F 0D`（左、左、插入 9、右、后删、回车）。必须从板子的后续 LIST 读到 `30 PRINT 294`，且 RUN 在独立结果行返回 294；只在屏幕上回显不算通过。
