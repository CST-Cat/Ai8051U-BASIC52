# This file is executed by lower.py, sharing its build context.
# Lower data+maintenance hooks; resolve direct variable and code address in final SDCC map.
BPR=int.from_bytes(image[sym['BPR']-org:sym['BPR']-org+2],'little')
fixed={n:sym[n] for n in ['ERR','ERRAT','PROGEND','BPR','BFREE','TCEND','HOT']}
(R/'target.h').write_text('\n'.join('#define TC_'+n+' '+str(k) for n,k in fixed.items())+'\n#define PROGRAM '+str(BPR)+'\n')
records=[]
for i,v in enumerate(image):
    if v:records+=list((i+org).to_bytes(2,'little'))+[v]
(R/'data.inc').write_text(','.join(map(str,records)))
if not (out/'host.map').exists() or '--prepare' in __import__('sys').argv:exit(0)
mp=(out/'host.map').read_text();m={}
for l in mp.splitlines():
    z=re.match(r'^\s*(?:[A-Z]:\s*)?([0-9A-Fa-f]{8})\s+_(\w+)\s',l)
    if z:m[z[2]]=int(z[1],16)
rst=(out/'monitor.rst').read_text()
for name in ('cf','sf','zf'):
    z=re.search(r'^\s*([0-9A-F]{6})\s+\d+\s+_'+name+r'::',rst,re.M); assert z,name
    m[name]=int(z[1],16)
names=['ra','rb','rc','rd','re','rh','rl','sl','sh','tmp','t0','t1','savsp']
prefix=[n+' EQU '+h(m['regg']+i) for i,n in enumerate(names)]
prefix += [s+' BIT '+h(m[k]) for k,s in [('cf','flagc'),('zf','flagz'),('sf','flagsign')]]
prefix += ['ORG 03000H','MOV savsp,SP','MOV sh,#064H','MOV sl,#0','LJMP '+lab(sym['HOT'])]
prefix+=('''
setzs: MOV C,ACC.7
MOV flagsign,C
CLR flagz
JNZ szdone
SETB flagz
szdone: RET
wguard: PUSH ACC
MOV A,DPH
CLR C
SUBB A,#06H
JC fault
MOV A,DPH
CLR C
SUBB A,#064H
JNC fault
POP ACC
RET
vpush: MOV A,sl
CLR C
SUBB A,#2
MOV sl,A
MOV DPL,A
MOV A,sh
SUBB A,#0
MOV sh,A
MOV DPH,A
CLR C
SUBB A,#060H
JC fault
MOV A,t0
MOVX @DPTR,A
INC DPTR
MOV A,t1
MOVX @DPTR,A
RET
vpop: MOV DPL,sl
MOV DPH,sh
MOVX A,@DPTR
MOV t0,A
INC DPTR
MOVX A,@DPTR
MOV t1,A
INC DPTR
MOV sl,DPL
MOV sh,DPH
RET
vret: LCALL vpop
MOV A,t0
CLR C
SUBB A,#0
MOV t0,A
MOV A,t1
SUBB A,#6
JC fault
MOV t1,A
CLR C
SUBB A,#HIGH SIZEPLUS
JNC fault
MOV A,t0
ADD A,t0
MOV t0,A
MOV A,t1
RLC A
MOV t1,A
MOV A,#LOW jumptable
ADD A,t0
MOV DPL,A
MOV A,#HIGH jumptable
ADDC A,t1
MOV DPH,A
CLR A
MOVC A,@A+DPTR
MOV tmp,A
MOV A,#1
MOVC A,@A+DPTR
MOV DPL,A
MOV DPH,tmp
CLR A
JMP @A+DPTR
fault:
MOV DPTR,#ERRCELL
MOV A,#100
MOVX @DPTR,A
finished:
MOV SP,savsp
RET
'''.replace('SIZEPLUS',h(end-org+255)).replace('ERRCELL',h(sym['ERR']))).splitlines()
prefix+= [lab(sym['MC10'])+':','LJMP '+lab(sym['MCESET'])]
for off in [0,0x103,0x106,0x109,0x10c,0x10f,0x112,0x115,0x118]:
    prefix.append(lab(off)+':')
    if off==0:prefix.append('LJMP finished')
    elif off==0x106:prefix+=['MOV DPL,ra','LCALL '+h(m['putio']),'LJMP vret']
    elif off==0x103:prefix+=['LCALL '+h(m['inputio']),'MOV ra,DPL','LJMP vret']
    elif off==0x109:prefix+=['LCALL '+h(m['readyio']),'MOV ra,DPL','LJMP vret']
    else:prefix+=['LJMP '+lab(sym['MCESET'])]
# Inline literal DB error byte follows CALL ESET; these bytes are never instruction entry points.
rt=[native.get(i,'fault') for i in range(org,end)]
tail=['jumptable:']+['DW '+','.join(rt[i:i+8]) for i in range(0,len(rt),8)]+['END']
asm='\n'.join(prefix+a+tail)
asm=asm.replace('MOV t0,flags','CLR A\nMOV C,flagc\nMOV ACC.0,C\nMOV C,flagz\nMOV ACC.6,C\nMOV C,flagsign\nMOV ACC.7,C\nMOV t0,A').replace('MOV flags,t0','MOV A,t0\nMOV C,ACC.0\nMOV flagc,C\nMOV C,ACC.6\nMOV flagz,C\nMOV C,ACC.7\nMOV flagsign,C')
asm=re.sub(r'\b(rd|rc|ra|rb|re|rh|rl|sl|sh|t0|t1|tmp|savsp)\b',r'n_\1',asm)
(out/'native.a51').write_text(asm+'\n')
tool=Path(__import__('os').environ['ASEMW'])
proc=subprocess.run([str(tool),'native.a51','native.hex','native.lst'],cwd=out,capture_output=True)
if proc.returncode:
    print(proc.stdout.decode(errors='replace')[-2000:])
    ls=(out/'native.lst').read_text(errors='replace').splitlines()
    for j,l in enumerate(ls):
        if '**** ' in l:print(ls[j-1].strip(),l.strip())
    raise SystemExit(1)
