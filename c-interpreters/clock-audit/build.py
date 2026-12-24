from pathlib import Path
import subprocess,shutil,hashlib,os,json,re,concurrent.futures
root=Path(__file__).resolve().parent
croot=root.parent
base=root/'out';base.mkdir(exist_ok=True)
sdk=Path(os.environ['AI8051U_BASIC52']);sd=Path(os.environ['SDCC_BIN'])
os.environ['PATH']=str(sd)+os.pathsep+os.environ['PATH']
shutil.copyfile(root/'clock_diag.h',base/'clock_diag.h')
orig={'tiny':croot/'tiny-c','little':croot/'little-c','ci0':croot/'ci0'}
def parse(p):
 m={};eof=False
 for line in p.read_text().splitlines():
  a=bytes.fromhex(line[1:]);assert len(a)==a[0]+5 and sum(a)%256==0 and not eof
  if a[3]==1:eof=True;continue
  assert a[3]==0
  off=int.from_bytes(a[1:3],'big')
  for i,v in enumerate(a[4:-1]):assert off+i not in m;m[off+i]=v
 assert eof
 return m
def build(name):
 src=orig[name];d=base/name;d.mkdir(exist_ok=True);out=d/'out';out.mkdir(exist_ok=True)
 bridge=(src/('out/usb.c' if name=='tiny' else 'usb.c')).read_text('utf8')
 marker='if(!rn||rn>63){usb_OUT_done();continue;}'
 assert marker in bridge
 bridge=bridge.replace(marker,'if(!rn&&diag_match()){usb_OUT_done();diag_reply();continue;}'+marker)
 bridge=bridge.replace('unsigned char tx[64],tn,rp,rn;', 'unsigned char tx[64],tn,rp,rn;\n#include "clock_diag.h"')
 bridge=bridge.replace('usb_start_recoverable();','usb_start_recoverable();diag_init();')
 assert '#include "clock_diag.h"' in bridge and 'diag_init();' in bridge
 (d/'usb.c').write_text(bridge,encoding='ascii')
 flags=[str(sd/'sdcc.exe'),'-mmcs51','--model-large','--opt-code-size','--std-sdcc99','-I'+str(sdk/'vendor'),'-I'+str(sdk/'src'),'-I'+str(base),'-I'+str(src)]
 def run(cmd,cwd=out):
  p=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True,encoding='utf8',errors='replace')
  with (out/'build.log').open('a',encoding='utf8') as f:f.write(repr(cmd)+'\n'+p.stdout+p.stderr+'\n')
  if p.returncode:raise RuntimeError((name,p.stdout[-900:],p.stderr[-900:]))
 run(flags+['-c',str(d/'usb.c'),'-o','usb.rel'])
 if name=='tiny':
  for f in ['monitor.rel','monitor.lst','monitor.sym']:shutil.copyfile(src/'out'/f,out/f)
  run(flags+['--xram-loc','0x6500','--xram-size','0x1b00','--code-size','0x3000','--iram-size','256','-L'+str(sdk/'vendor'),'-lUSB_HID_SDCC','usb.rel','monitor.rel','-o','host.ihx'])
  for f in ['lower.py','engine_tail.py']:
   s=(src/f).read_text('utf8').replace("R.parent/'Ai8051U-BASIC52/ports/tools/asem5113/ASEMW.EXE'","Path(os.environ['ASEMW'])")
   (d/f).write_text(s,encoding='utf8')
  (d/'upstream').mkdir(exist_ok=True);shutil.copyfile(src/'upstream/tc.asm',d/'upstream/tc.asm')
  run(['python',str(d/'lower.py')],d)
  low=parse(out/'host.ihx');high=parse(out/'native.hex')
  assert min(high)==0x3000 and max(low)<0x3000 and low.keys().isdisjoint(high.keys())
  (out/'ClockAudit.hex').write_text('\n'.join((out/'host.ihx').read_text().splitlines()[:-1]+(out/'native.hex').read_text().splitlines())+'\n')
  assert parse(out/'ClockAudit.hex')==low|high
  mem=(out/'host.mem').read_text()
 else:
  core='ci0_port' if name=='ci0' else 'little-port'
  for f in [core+'.rel',core+'.lst',core+'.sym']:
   shutil.copyfile(src/'out'/f,out/f)
  run(flags+['--iram-size','256','--xram-loc','0x0001','--xram-size','0x7fff','--code-size','0xfc00','-L'+str(sdk/'vendor'),'-lUSB_HID_SDCC','usb.rel',core+'.rel','-o','ClockAudit.hex'])
  mem=(out/'ClockAudit.mem').read_text()
 rom=parse(out/'ClockAudit.hex');assert rom[11]==2 and max(rom)<0xfc00
 h=hashlib.sha256((out/'ClockAudit.hex').read_bytes()).hexdigest()
 original=src/'out'/({'tiny':'TinyC1978.hex','little':'LittleC.hex','ci0':'ci0.hex'}[name])
 expected=json.loads((src/'build-manifest.json').read_text())['sha256']
 assert hashlib.sha256(original.read_bytes()).hexdigest()==expected, 'First rebuild the verified baseline'
 source={'original_firmware':original.name,'original_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),'new_sha256':h,'bytes':len(rom),'span':max(rom)+1,'core_object': ('monitor.rel' if name=='tiny' else core+'.rel'),'core_obj_sha256':hashlib.sha256((out/('monitor.rel' if name=='tiny' else core+'.rel')).read_bytes()).hexdigest(),'clock_vector_hex':bytes(rom[i] for i in range(11,14)).hex(),'mem':mem[-550:]}
 (out/'clock-build.json').write_text(json.dumps(source,indent=2),encoding='utf8')
 (out/'release.json').write_text(json.dumps({'sha256':h,'original_sha256':source['original_sha256'],'file':'ClockAudit.hex'},indent=2),encoding='utf8')
 reference=json.loads((root/'clock-results.json').read_text())['ports'][name]['diagnostic_sha256']
 assert h==reference,(name,h,reference)
 print(name,h,source['span'],source['mem'][-240:],flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
 for task in [ex.submit(build,name) for name in orig]: task.result()
