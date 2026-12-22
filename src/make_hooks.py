#!/usr/bin/env python3
from pathlib import Path
import re
m=Path('build/usb_bridge.map').read_text()
def sym(name):
    return int(re.search(r'(?m)^C:\s+([0-9A-Fa-f]+)\s+_'+name+r'\s',m).group(1),16)
# fixed code addresses and memory ownership (all addresses chip-native)
# Basic: IRAM 00-7f and XRAM 0000-6f00. C: upper stack, XRAM 7400-7fff.
# Swap the shared C globals and Basic lower context on every console call.
s=['.module hooks','.area HOOKS (ABS,CODE)','.org 0x3000','enter_basic:', 'anl 0xaf,#0x7f','clr 0xaf ; EA bit','mov psw,#0','mov r0,#8','mov dptr,#0x7108','save_initial:', 'mov a,@r0','movx @dptr,a','inc r0','inc dptr','cjne r0,#0x30,save_initial','ljmp 0x0389']
for i,name in enumerate(['put','get','ready']):
    p=f'{name}_'
    s += [f'.org 0x{0x3100+i*0x100:04x}',f'{p}hook:', 'push 0x21','mov 0x21,sp','mov sp,#0x80','push acc','push b','push dpl','push dph','push psw','push 0xa8','push 0xaf']
    s += [f'push {r}' for r in range(8)]
    if name=='put':s += ['mov a,r5','mov dptr,#0x72fc','movx @dptr,a']
    s += ['mov 0xa8,#0','anl 0xaf,#0x7f','mov psw,#0','mov r0,#8','mov dptr,#0x7208',p+'save_basic:','mov a,@r0','movx @dptr,a','inc r0','inc dptr','cjne r0,#0x30,'+p+'save_basic','mov r0,#8','mov dptr,#0x7108',p+'restore_c:','movx a,@dptr','mov @r0,a','inc r0','inc dptr','cjne r0,#0x30,'+p+'restore_c','orl 0xaf,#0x80','setb 0xaf',f'lcall 0x{sym("br_"+name):04x}','clr 0xaf','anl 0xaf,#0x7f','mov psw,#0','mov r0,#8','mov dptr,#0x7108',p+'save_c:','mov a,@r0','movx @dptr,a','inc r0','inc dptr','cjne r0,#0x30,'+p+'save_c','mov r0,#8','mov dptr,#0x7208',p+'restore_basic:','movx a,@dptr','mov @r0,a','inc r0','inc dptr','cjne r0,#0x30,'+p+'restore_basic']
    # saved ACC at 0x81, PSW at 0x85 after switching to upper stack
    if name=='get':s += ['mov dptr,#0x72fc','movx a,@dptr','anl a,#0x7f','mov r0,#0x81','mov @r0,a']
    if name=='ready':s += ['mov dptr,#0x72fc','movx a,@dptr','mov r0,#0x85','jz '+p+'notready','mov a,@r0','orl a,#0x80','sjmp '+p+'carrydone',p+'notready:','mov a,@r0','anl a,#0x7f',p+'carrydone:','mov @r0,a']
    s += [f'pop {r}' for r in range(7,-1,-1)] + ['pop 0xaf','pop 0xa8','pop psw','pop dph','pop dpl','pop b','pop acc','mov sp,0x21','pop 0x21','ret']
Path('build/hooks.asm').write_text('\n'.join(s)+'\n')
