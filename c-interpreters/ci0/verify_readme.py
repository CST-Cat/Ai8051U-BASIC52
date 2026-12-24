from pathlib import Path
import subprocess,sys,os,json,re,time,hashlib
r=Path(__file__).resolve().parent;o=r/'out'/'readme-tests';o.mkdir(exist_ok=True)
b=Path(os.environ["SDCC_BIN"]);os.environ['PATH']=str(b)+os.pathsep+os.environ['PATH']
flags=['sdcc','-mmcs51','--model-large','--opt-code-size','--std-sdcc99']
cases=[('readme-code','test1-calc.c','.code',''),('readme-trace','test2-while.c','.trace',''),('readme-recursive20','test4-recursive.c','','20'),('source-token-flag','test0-hello.c','.token','')]
ref=r/'out/readme-tests/reference'
ref.mkdir(exist_ok=True)
subprocess.run(['gcc','-D_GNU_SOURCE',str(r/'upstream/ci0.c'),'-o',str(ref/'ci0-original.exe')],check=True)
for name,file,mode,arg in cases:
 original=subprocess.run([str(ref/'ci0-original.exe')]+(['-'+mode[1:]] if mode else [])+[str(r/'upstream/test'/file)]+([arg] if arg else []),text=True,capture_output=True)
 assert not original.stderr,original.stderr
 want=original.stdout+'return '+str(original.returncode)+'\n'
 (ref/(name+'.txt')).write_text(want,encoding='ascii')

 src=(r/'upstream/test'/file).read_text()
 c=o/name;c.mkdir(exist_ok=True)
 data='.new\r'+src.replace('\r','').replace('\n','\r')+'\r'+(mode+'\r' if mode else '')+'.run '+arg+'\r'
 h='#include <stdint.h>\nextern void ci_banner(void);extern void ci_line(char);\nvolatile __xdata __at(0x6200) char capture[7000];volatile __xdata __at(0x7ffe) char done;\nstatic uint16_t j;void outc(char c){if(j<6999)capture[j++]=c;}\nstatic const __code char input[]='+json.dumps(data)+';\nstatic volatile __xdata uint16_t idx;void main(void){j=0;ci_banner();for(idx=0;input[idx];idx++)ci_line(input[idx]);capture[j]=0;done=0x55;for(;;){};}'
 (c/'probe.c').write_text(h,encoding='ascii')
 subprocess.run(flags+['-c','probe.c'],check=True,cwd=c)
 subprocess.run(flags+['--iram-size','256','--xram-loc','1','--xram-size','0x61ff','probe.rel',str(r/'out/ci0_port.rel'),'-o','probe.ihx'],check=True,cwd=c)
 st=time.monotonic()
 res=subprocess.run([str(b/'s51.exe'),'-t','C52','-b','-q','-c','-','probe.ihx'],input='break xram w 0x7ffe\nrun\nstate\ndump /h xram 0x6200 0x7d57\nquit\n',text=True,capture_output=True,cwd=c,timeout=300)
 log=res.stdout+res.stderr;(c/'sim.log').write_text(log,encoding='utf8')
 vals=[]
 for line in log.splitlines():
  m=re.match(r'\s*0x[67][0-9a-fA-F]{3}\s+((?:[0-9a-fA-F]{2}\s+){1,8})',line)
  if m: vals.extend(bytes.fromhex(m[1]))
 out=bytes(vals).split(b'\0')[0].decode('ascii','replace').replace('\r','');(c/'transcript.txt').write_text(out,encoding='utf8')
 actual=out.split('ci0> ')[-2]
 print('same expected', actual==want,flush=True)
 if actual != want:
  import difflib
  print(''.join(difflib.unified_diff(want.splitlines(True),actual.splitlines(True)))[:1200])
  raise AssertionError((name,actual[:350],want[:350]))
 print(name,'sim seconds',time.monotonic()-st,'completed',('Event break' in log),'lenout',len(out),'---\n',out[:700],'\n... END:',out[-240:],flush=True)
 print(re.findall(r'(?:Inst|Ticks|VClks|Clks|Fetch)=[0-9]+',log[:3000]))
