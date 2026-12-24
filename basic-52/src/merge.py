#!/usr/bin/env python3
from pathlib import Path
import re,sys

def load(p):
    mem={};ext=0
    for line in Path(p).read_text().splitlines():
        if not line.startswith(':'):continue
        b=bytes.fromhex(line[1:]);assert sum(b)&255==0, p
        addr=int.from_bytes(b[1:3],'big');typ=b[3]
        if typ==0:
            for i,d in enumerate(b[4:4+b[0]]):mem[ext+addr+i]=d
        elif typ==4:ext=int.from_bytes(b[4:6],'big')<<16
        elif typ==2:ext=int.from_bytes(b[4:6],'big')<<4
        elif typ==1:break
    return mem

def encode(m,out):
    def record(a,b,t=0):
        r=bytes([len(b),a>>8,a&255,t])+b;return ':'+(r+bytes([-sum(r)&255])).hex().upper()
    lines=[]
    for a in range(0,65536,16):
        if any(a+i in m for i in range(16)):lines.append(record(a,bytes(m.get(a+i,255) for i in range(16))))
    lines.append(':00000001FF');Path(out).write_text('\n'.join(lines)+'\n')

rom=load('vendor/basic52-v1.2a.hex');assert len(rom)==8192
m=rom.copy()
# Relocate original page-zero lookup tables away from the STC USB vector.
for a in range(0x100):m[0x5000+a]=rom[a]

def patch(a,old,new):
    old=bytes.fromhex(old);new=bytes.fromhex(new);assert len(old)==len(new);assert bytes(m[i] for i in range(a,a+len(old)))==old,hex(a)
    for i,b in enumerate(new):m[a+i]=b
# 8-bit CPU native execution, 128-byte BASIC internal stack; USB has own upper stack.
patch(0x0000,'618937','025180')  # diagnostic LED before SDCC startup
# P2 LEDs on the STC Optimus board are low-active; P2 quasi-bidirectional.
for i,b in enumerate(bytes.fromhex('75950075960075a0fe028000')):m[0x5180+i]=b
patch(0x0389,'75985a','d29900')  # do not enable legacy UART0; TI=1
patch(0x03ad,'915b','0000')      # do not probe/enable 256-byte legacy RAM stack
patch(0x03f5,'bbe0ef','bb6fef')  # reserve 0x7000 onward for firmware services
patch(0x0422,'e4fbf9','02043c')  # skip UART autobaud, already waited for space via USB
# VM vectors / original table consumers
patch(0x0f9f,'900000','905000')
patch(0x0fbb,'900057','905057')
patch(0x193d,'900047','905047')
# Original native BASIC-52 console endpoints: only the hardware I/O changes.
patch(0x074e,'3099fdc2998d99','12310002075500')
patch(0x0790,'3098fde599c298c2e7','123200020799000000')
patch(0x07c7,'a29822','023300')
# All binaries are encoded as 8051 8-bit instructions. Retain code-space separation.
for file in ('build/hooks.ihx','build/usb_bridge.ihx'):
    for addr,b in load(file).items():
        assert addr not in m, (file,hex(addr));m[addr]=b
isr=int(re.search(r'(?m)^C:\s+([0-9A-Fa-f]+)\s+_usb_isr\s',Path('build/usb_bridge.map').read_text()).group(1),16)
for i,b in enumerate(bytes([2,isr>>8,isr&255])):m[0xcb+i]=b
assert max(m)<65536
encode(m,'build/ai8051u-basic52.hex');Path('build/ai8051u-basic52.bin').write_bytes(bytes(m.get(a,255) for a in range(max(m)+1)))
print('Built',len(m),'defined bytes,',max(m)+1,'flash span; USB ISR=',hex(isr))
