# BASIC USB 原生编辑终端（V1.4 beta4）

此独立选项把键直接送进 Ai8051U 的 USB HID，屏幕内容和编辑回显由板上 BASIC 产生。不会替换固件、旧终端模式或 Mac 的 `basic` 别名。适用于已经运行 V1.4 beta4 的板；V1.31 继续用原来的 `basic`。

Windows（示例路径请换成实际 BASIC-52 工程位置；原独立安装路径仍然可用）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File D:\Ai8051U-Interpreters\basic-52\basic.ps1 -NativeEditor
```

Mac 在已有 tmux 窗口内通过 SSH，一次性使用，不修改别名或配置：

```zsh
(
  tty_state=$(stty -g </dev/tty) || exit
  trap 'stty "$tty_state" </dev/tty' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  stty raw -echo </dev/tty || exit
  ssh -T -o BatchMode=yes windows-user@windows-tailnet-host \
    'powershell -NoProfile -ExecutionPolicy Bypass -File D:\Ai8051U-Interpreters\basic-52\basic.ps1 -NativeEditor'
)
```

这里用 `ssh -T` 和本地 raw tty，让 ESC、退格等字节原样到达 Windows，退出后恢复本地终端。请先关闭占用同一 HID 的旧会话。

- 输入 `30.` 回车召回已有第 30 行，然后用 ←/→、插入、Backspace、Delete 编辑；再次回车让板子保存。普通 Backspace（终端发 08 或 7F）送板端 08；常见的 Delete 序列 ESC [ 3 ~ 送板端 7F。双按 Esc 清空板端输入；它不会退出。
- 支持 bracketed paste。粘贴文本自动按 CR/LF/CRLF 分行，等板端真实提示符再发下一行。最后一行没有换行也会提交，不会把粘贴的 `.exit` 当宿主命令。
- `.exit` 是宿主命令，仅在干净新行手输完整的小写 `.exit` 后按回车才退出；已召回一行或编辑过程中请用 Ctrl-D。Ctrl-D 立即退出，不提交未完成行；若板子已在输入提示符，会送双 Esc 清掉还没提交的编辑。Ctrl-C 仍送给板上 BASIC，不当作宿主退出。

离线验收（不开 HID）：

```powershell
cd D:\Ai8051U-Interpreters\basic-52
python -B .\src\test_native_basic_editor.py
```
