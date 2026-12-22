#!/usr/bin/env python3
# Executes the real patched BASIC-52 8051 machine code in uCsim, with USB
# transport replaced by a deterministic 8051 test mailbox. NOT a USB simulation.
from pathlib import Path
import subprocess,re
from merge import load,encode
m=load('build/ai8051u-basic52.hex')
def write(a,hex):
 for i,b in enumerate(bytes.fromhex(hex)):m[a+i]=b
# Startup directly to legacy interpreter, keep real ROM's memory and table patches.
write(0,'020389');write(0xcb,'320000')
# Output buffer uses XRAM address 0x6000? BASIC reserves through 0x6f00, so use 0x7000 output.
# V1.2a output: R5 and all registers preserved, put byte in simulator serial register SBUF.
# Use fixed memory ring positions initialized by debugger; pointers stored at 0x73fc/73fd.
# Output actual serial via existing SBUF with TI wait? For deterministic output use XRAM log via pointers.
asm='''
.module testio
.area TEST (ABS,CODE)
.org 0x3100
push acc
push dpl
push dph
mov dptr,#0x73fc
movx a,@dptr
inc a
movx @dptr,a
dec a
mov dpl,a
mov dph,#0x70
mov a,r5
movx @dptr,a
pop dph
pop dpl
pop acc
ret
.org 0x3200
push dpl
push dph
getstart: mov dptr,#0x73fd
movx a,@dptr
mov dpl,a
mov dph,#0x71
movx a,@dptr
jz waitchar
push acc
mov dptr,#0x73fd
movx a,@dptr
inc a
movx @dptr,a
pop acc
pop dph
pop dpl
ret
waitchar: sjmp getstart
.org 0x3300
push acc
push dpl
push dph
mov dptr,#0x73fd
movx a,@dptr
mov dpl,a
mov dph,#0x71
movx a,@dptr
jz nochar
setb c
sjmp statusdone
nochar: clr c
statusdone: pop dph
pop dpl
pop acc
ret
'''
Path('build/sim.asm').write_text(asm)
subprocess.run(['sdas8051','-los','build/sim.rel','build/sim.asm'],check=True)
subprocess.run(['sdld','-i','build/sim.ihx','build/sim.rel'],check=True)
m.update(load('build/sim.ihx'));encode(m,'build/sim-basic.hex')
lines=[b'PRINT 2+3\r',b'10 FOR I=1 TO 3\r',b'20 PRINT I\r',b'30 NEXT I\r',b'RUN\r',b'PRINT 6*7\r']
cmd='set memory xram 0x73fc 0 0\nset memory xram 0x7100 0\nstep 1500000\n'
offset=0
for line in lines:
    cmd+=f'set memory xram {0x7100+offset:#x} '+' '.join(hex(c) for c in line+b'\0')+'\nstep 500000\n'
    offset+=len(line)
cmd+='dump xram 0x7000 0x70ff\ndump xram 0x73fc 0x73fd\nquit\n'
r=subprocess.run(['s51','-t','51','-c','-','build/sim-basic.hex'],input=cmd,text=True,capture_output=True,timeout=30)
Path('build/sim.log').write_text(r.stdout+r.stderr)
output=bytearray(); capture=False
for line in r.stdout.splitlines():
    match=re.match(r'0x70[0-9a-f]{2}\s+((?:[0-9a-f]{2} ){0,7}[0-9a-f]{2})',line)
    if match:output.extend(bytes.fromhex(match.group(1)))
count=re.findall(r'0x73fc\s+([0-9a-f]{2}) [0-9a-f]{2}',r.stdout)
if count:output=output[:int(count[-1],16)]
print(output.decode('ascii','replace'))
assert b'BASIC V1.2a' in output and b' 5 ' in output and b' 42 ' in output and b' 1 ' in output and b' 2 ' in output and b' 3 ' in output, output
print('PASS: native BASIC-52 banner, arithmetic, multi-line FOR/NEXT and RUN')
