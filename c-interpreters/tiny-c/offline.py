"""Hardware-free verification: execute the release 8051 machine code; substitute only HID I/O and USB hardware startup."""
from pathlib import Path
import re,subprocess,sys,json
root=Path(__file__).resolve().parent; o=root/'out'; tools=Path(__import__('os').environ['SDCC_BIN'])
def hexread(p):
 m={}
 for l in p.read_text().splitlines():
  b=bytes.fromhex(l[1:]);assert sum(b)%256==0
  if b[3]==1:break
  a=int.from_bytes(b[1:3],'big');m.update({a+i:v for i,v in enumerate(b[4:-1])})
 return m
def hexwrite(p,m):
 left=sorted(m);i=0;lines=[]
 while i<len(left):
  a=left[i];data=[]
  while i<len(left) and left[i]==a+len(data) and len(data)<16:data.append(m[left[i]]);i+=1
  b=bytes((len(data),a>>8,a&255,0,*data));lines.append(':'+ (b+bytes([-sum(b)&255])).hex().upper())
 p.write_text('\n'.join(lines+[':00000001FF'])+'\n')
def run(lines,steps=5000000):
 get=lambda n:int(re.search(r'^\s*([0-9A-F]{6})\s+\d+\s+_'+n+r':+',(o/'usb.rst').read_text(),re.M)[1],16)
 m=hexread(o/'TinyC1978.hex')
 for k,x in [('outc',0xfb00),('inputio',0xfb50)]:m.update({get(k)+i:v for i,v in enumerate([2,x>>8,x&255])})
 m[get('usb_start_recoverable')]=0x22
 m.update({get('readyio')+i:v for i,v in enumerate([0x75,0x82,0,0x22])})
 s="""ORG 0FB00H
 PUSH ACC
 PUSH 0
 PUSH 1
 MOV R1,DPL
 MOV DPTR,#08002H
 MOVX A,@DPTR
 MOV R0,A
 INC DPTR
 MOVX A,@DPTR
 MOV DPH,A
 MOV DPL,R0
 MOV A,R1
 MOVX @DPTR,A
 INC DPTR
 MOV R0,DPL
 MOV R1,DPH
 MOV DPTR,#08002H
 MOV A,R0
 MOVX @DPTR,A
 INC DPTR
 MOV A,R1
 MOVX @DPTR,A
 POP 1
 POP 0
 POP ACC
 RET
 ORG 0FB50H
 PUSH 0
 PUSH 1
 MOV DPTR,#08000H
 MOVX A,@DPTR
 MOV R0,A
 INC DPTR
 MOVX A,@DPTR
 MOV DPH,A
 MOV DPL,R0
 MOVX A,@DPTR
 JNZ input_avail
 LJMP 0FB90H
input_avail: PUSH ACC
 INC DPTR
 MOV R0,DPL
 MOV R1,DPH
 MOV DPTR,#08000H
 MOV A,R0
 MOVX @DPTR,A
 INC DPTR
 MOV A,R1
 MOVX @DPTR,A
 POP ACC
 MOV DPL,A
 POP 1
 POP 0
 RET
 ORG 0FB90H
done_off: SJMP done_off
 END"""
 (o/'fixture.a51').write_text(s+'\n')
 subprocess.run([str(Path(__import__('os').environ['ASEMW'])),'fixture.a51','fixture.hex','fixture.lst'],cwd=o,capture_output=True,check=True)
 m.update(hexread(o/'fixture.hex'));hexwrite(o/'offline-only.hex',m)
 inp=('\r'+'\r'.join(lines)+'\r\0').encode('ascii');script='set memory xram 0x8000 0x0 0x81 0x0 0xa0\n'
 for i in range(0,len(inp),100):script+='set memory xram '+hex(0x8100+i)+' '+' '.join(map(hex,inp[i:i+100]))+'\n'
 script+='break 0xfb90\nstep '+str(steps)+'\ndump xram 0x8000 0x800f 16\ndump xram 0xa000 0xbfff 16\ndump xram 0x0600 0x068f 16\nstate\nquit\n'
 p=subprocess.run([str(tools/'ucsim_51.exe'),'-t','C52','-b','-q','-c','-','offline-only.hex'],cwd=o,input=script.encode(),capture_output=True,timeout=140)
 txt=p.stdout.decode('latin1');(o/'offline-trace.log').write_text(txt,encoding='latin1')
 data={}
 for l in txt.splitlines():
  z=re.match(r'^0x([0-9a-f]+)\s+((?:[0-9a-f]{2}\s+){16})',l,re.I)
  if z:data.update({int(z[1],16)+i:v for i,v in enumerate(bytes.fromhex(z[2]))})
 end=(data.get(0x8003,0)<<8)+data.get(0x8002,0);s=bytes(data.get(i,0) for i in range(0xa000,min(end,0xc000))).decode('ascii','backslashreplace')
 if not s.endswith('tc> '):raise RuntimeError(repr(s[-500:])+txt[-1500:])
 return s
if __name__=='__main__': print(repr(run(sys.argv[1:] or ['pn 6*7'])))
