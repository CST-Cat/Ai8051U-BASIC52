"""Instruction-level uCsim qualification of the *actual* little-port.rel.
No real USB, no flashing and no OS VM. Test shim replaces only lc_get/lc_out.
Capture is intentionally in upper simulated XRAM, outside the physical board.
"""
from pathlib import Path
import argparse,sys,os,subprocess as sp,re,json,hashlib,shutil
from suite import cases,commands,split_prompts,validate,IDENTITY
ROOT=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--object',type=Path,default=ROOT/'out/little-port.rel');ap.add_argument('--label',default='native');ap.add_argument('--timeout',type=float,default=120);args=ap.parse_args()
rel=args.object.resolve();assert rel.is_file(),rel
assert re.fullmatch(r'[\w-]+',args.label)
out=ROOT/'tests'/('sim-'+args.label);out.mkdir(exist_ok=True)
sd=Path(os.environ["SDCC_BIN"]);env={**os.environ,'PATH':str(sd)+os.pathsep+os.environ['PATH']}
def cstr(v):
 # C89-safe ASCII string with standard escaped special characters.
 return json.dumps(v,ensure_ascii=True)
cs=cases()
driver=r"""
#include <stdint.h>
extern void lc_banner(void);
extern void lc_line(char c);
volatile __xdata __at(0x9000) unsigned char capture[0x4f00];
volatile __xdata __at(0xfffc) unsigned int capture_len;
volatile __xdata __at(0xfffe) unsigned char done;
static unsigned int used,ipos,ilen;
static const __code char *input;
static void stop(unsigned char code){capture_len=used;done=code;for(;;){}}
void lc_out(char c){if(used>=sizeof(capture)-1)stop(0xEF);capture[used++]=(unsigned char)c;}
char lc_get(void){if(ipos>=ilen)stop(0xEE);return input[ipos++];}
static void send(const __code char *s){while(*s)lc_line(*s++);}
static void marker(unsigned char tag,unsigned char n){lc_out(30);lc_out(tag);lc_out('0'+n/10);lc_out('0'+n%10);lc_out(30);}
"""
for i,c in enumerate(cs):
 src='\r'.join(commands(c))+'\r';inp=''.join(x['data'] for x in c['input'])
 driver+=f'\nstatic const __code char s{i}[]={cstr(src)};\nstatic const __code char i{i}[]={cstr(inp)};\n'
driver+='\nvoid main(void){used=0;ipos=ilen=0;lc_banner();'
for i,c in enumerate(cs):
 driver+=f'\nmarker(\'S\',{i});input=i{i};ipos=0;ilen=sizeof(i{i})-1;send(s{i});if(ipos!=ilen){{marker(\'E\',{i});stop(0xED);}}marker(\'F\',{i});'
driver+='\nstop(0xAA);}\n'
(out/'fixture.c').write_text(driver,encoding='ascii')
flags=[str(sd/'sdcc.exe'),'-mmcs51','--model-large','--opt-code-size','--std-sdcc99']
for cmd in (flags+['-c','fixture.c','-o','fixture.rel'],flags+['--xram-loc','1','--xram-size','0x7fff','fixture.rel',str(rel),'-o','fixture.ihx']):
 z=sp.run(cmd,cwd=out,env=env,capture_output=True,text=True)
 with (out/'build.log').open('a',encoding='utf8') as f:f.write(repr(cmd)+'\n'+z.stdout+z.stderr+'\n')
 if z.returncode:raise RuntimeError(z.stdout+z.stderr)
stdin='break xram w 0xfffe\nrun\ndump /h xram 0x9000 0xdeff\ndump /h xram 0xfffc 0xfffe\nquit\n'
try:
 run=sp.run([str(sd/'s51.exe'),'-b','-q','-c','-','fixture.ihx'],cwd=out,input=stdin,capture_output=True,text=True,timeout=args.timeout)
except sp.TimeoutExpired as e:
 (out/'sim-timeout.log').write_bytes((e.stdout or b'')+(e.stderr or b'') if isinstance(e.stdout,bytes) else str(e).encode())
 raise
log=run.stdout+run.stderr;(out/'sim.log').write_text(log,encoding='utf8',errors='replace')
mem={}
for line in log.splitlines():
 m=re.match(r'^\s*0x([0-9a-fA-F]{4})\s+(.*)',line)
 if not m:continue
 address=int(m[1],16)
 if not(0x9000<=address<0xdf00 or 0xfffc<=address<=0xfffe):continue
 # dump /h uses eight bytes per row, with shorter final rows.
 tokens=m[2].split()
 for i,x in enumerate(tokens[:8]):
  if not re.fullmatch(r'[0-9a-fA-F]{2}',x):break
  mem[address+i]=int(x,16)
assert all(x in mem for x in (0xfffc,0xfffd,0xfffe)),log[-900:]
size=mem[0xfffc]|mem[0xfffd]<<8;status=mem[0xfffe]
assert size<=0x4f00 and all(0x9000+i in mem for i in range(size)),(size,status,log[-900:])
raw=bytes(mem[0x9000+i] for i in range(size));(out/'transcript.bin').write_bytes(raw)
s=raw.decode('ascii',errors='replace');(out/'transcript.txt').write_text(s,encoding='utf8')
records=[]
for i,c in enumerate(cs):
 start=f'\x1eS{i:02d}\x1e';end=f'\x1eF{i:02d}\x1e'
 if start not in s or end not in s:records.append({'name':c['name'],'ok':False,'why':'incomplete fixture/input boundary'});continue
 text=s.split(start,1)[1].split(end,1)[0]
 try:result=validate(c,split_prompts(text))
 except Exception as e:result={'ok':False,'why':repr(e),'actual':text}
 records.append({'name':c['name'],**result})
report={'source':'offline MCS51 instruction-level uCsim; not target hardware or HID','object_sha256':hashlib.sha256(rel.read_bytes()).hexdigest(),'identity_found':IDENTITY in s,'capture_bytes':size,'done_status':status,'groups':records}
(out/'report.json').write_text(json.dumps(report,indent=2))
for c in records:print(('PASS' if c['ok'] else 'FAIL'),c['name'],'' if c['ok'] else str(c.get('why'))+' '+repr(c.get('actual',''))[:220])
print('sim result',sum(c['ok'] for c in records),'/',len(records),'status',hex(status),'capture',size)
sys.exit(0 if status==0xaa and all(c['ok'] for c in records) and report['identity_found'] else 1)
