"""Windows HID terminal for board-resident Little C. No host C evaluation."""
import argparse,ctypes as c,ctypes.wintypes as w,sys,time,threading,json,re
from pathlib import Path
from suite import cases,commands,validate,normalize,IDENTITY,PROMPT
ROOT=Path(__file__).resolve().parent
class Hid:
 def __init__(self,path):
  if 'vid_34bf&pid_ff01' not in path.lower():raise ValueError('Not the expected application HID')
  self.k=k=c.WinDLL('kernel32',use_last_error=True);H=w.HANDLE;D=w.DWORD
  class OV(c.Structure):_fields_=[('Internal',c.c_size_t),('InternalHigh',c.c_size_t),('Offset',D),('OffsetHigh',D),('hEvent',H)]
  self.OV=OV
  k.CreateFileW.argtypes=[w.LPCWSTR,D,D,c.c_void_p,D,D,H];k.CreateFileW.restype=H
  k.CreateEventW.argtypes=[c.c_void_p,w.BOOL,w.BOOL,w.LPCWSTR];k.CreateEventW.restype=H
  k.CloseHandle.argtypes=[H];k.WaitForSingleObject.argtypes=[H,D];k.WaitForSingleObject.restype=D
  k.ReadFile.argtypes=[H,c.c_void_p,D,c.POINTER(D),c.POINTER(OV)];k.WriteFile.argtypes=k.ReadFile.argtypes
  k.GetOverlappedResult.argtypes=[H,c.POINTER(OV),c.POINTER(D),w.BOOL];k.CancelIoEx.argtypes=[H,c.POINTER(OV)]
  self.h=k.CreateFileW(path,0xc0000000,3,None,3,0x40000000,None)
  if not self.h or self.h==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
 def close(self):
  if self.h:self.k.CloseHandle(self.h);self.h=None
 def io(self,fn,buf,ms):
  k=self.k;ev=k.CreateEventW(None,True,False,None);o=self.OV();o.hEvent=ev;n=w.DWORD()
  if not ev:raise c.WinError(c.get_last_error())
  try:
   if not fn(self.h,buf,len(buf),c.byref(n),c.byref(o)):
    e=c.get_last_error()
    if e!=997:raise c.WinError(e)
    if k.WaitForSingleObject(ev,ms)!=0:
     k.CancelIoEx(self.h,c.byref(o));k.GetOverlappedResult(self.h,c.byref(o),c.byref(n),True);return None
    if not k.GetOverlappedResult(self.h,c.byref(o),c.byref(n),False):raise c.WinError(c.get_last_error())
   return n.value
  finally:k.CloseHandle(ev)
 def send(self,b):
  for i in range(0,len(b),63):
   x=b[i:i+63];q=c.create_string_buffer(bytes([0,len(x)])+x+bytes(63-len(x)),65)
   if self.io(self.k.WriteFile,q,2000)!=65:raise IOError('HID write failed')
 def recv(self):
  q=c.create_string_buffer(65);n=self.io(self.k.ReadFile,q,200)
  if not n:return b''
  b=q.raw[:n]
  if len(b)<2 or b[1]>63 or b[1]+2>len(b):raise IOError('Malformed HID report '+b.hex())
  return b[2:2+b[1]]
 def line(self,line):self.send(line.encode('ascii')+b'\r')

def wait_for(h,predicate,timeout):
 deadline=time.monotonic()+timeout;buf=bytearray()
 while time.monotonic()<deadline:
  buf+=h.recv()
  if predicate(bytes(buf)):return bytes(buf)
  if len(buf)>65536:raise RuntimeError('Output limit exceeded')
 raise TimeoutError('No expected board response; got '+repr(bytes(buf[-500:])))
def prompt(h,timeout):return wait_for(h,lambda b:b.endswith(PROMPT.encode('ascii')),timeout)
def verify(h,timeout):
 # Probe an empty line, but do not send :help/source until lc> is present.
 # Drain any stale boot prompt/report before issuing the probe.
 first=bytearray()
 until=time.monotonic()+0.35
 while time.monotonic()<until:first.extend(h.recv())
 h.line('');first.extend(prompt(h,timeout))
 h.line(':help');answer=prompt(h,timeout)
 help_identity=b'Little C 1989 / Ai8051U: :new :list :run :help; enter program lines, then :run.\r\nlc> '
 if answer != help_identity:
  raise RuntimeError('Firmware help identity not verified; refusing input: '+repr(answer))
 banner=re.search(rb'Little C 1989 / Ai8051U [0-9.]+',bytes(first))
 if banner and banner.group(0)!=IDENTITY.encode('ascii'):
  raise RuntimeError('Firmware banner version mismatch: '+repr(banner.group(0)))
 return bytes(first)+answer

def run_case(h,case,timeout):
 rs=[];raw=[]
 for cmd in commands(case):
  h.line(cmd);data=bytearray()
  if cmd==':run':
   for step in case['input']:
    marker=step['wait_for'].encode('ascii')
    d=wait_for(h,lambda b: marker in b or b.endswith(PROMPT.encode('ascii')),timeout)
    data.extend(d)
    if marker not in d:raise RuntimeError('Program stopped before input marker: '+repr(d))
    h.send(step['data'].encode('ascii'))
  data.extend(prompt(h,timeout))
  raw.append(bytes(data).hex());rs.append(normalize(bytes(data)[:-len(PROMPT)]))
 return {'name':case['name'],'responses':rs,'raw_hex':raw,**validate(case,rs)}
def run_suite(h,label,timeout):
 out=ROOT/'tests'/('physical-'+label+'.json')
 records=[];report={'status':'RUNNING','transport':'Ai8051U application USB HID','identity':IDENTITY,'groups':records}
 def save():out.write_text(json.dumps(report,indent=2),encoding='utf8')
 save()
 try:
  for case in cases():
   try:r=run_case(h,case,timeout)
   except Exception as e:
    records.append({'name':case['name'],'ok':False,'transport_error':repr(e)});save();raise
   records.append(r);save();print('PASS' if r['ok'] else 'FAIL',case['name'],r.get('why',''),flush=True)
  report['status']='COMPLETE';save();return 0 if all(r['ok'] for r in records) else 1
 finally:
  if report['status']=='RUNNING':report['status']='INCOMPLETE';save()
def terminal(h,timeout):
 # A single reader receives while user writes. A running program can obtain
 # input using getnum/getche before printing its next prompt.
 ready=threading.Event();ready.set();stop=threading.Event();fault=[]
 def reader():
  tail=b''
  while not stop.is_set():
   try:
    b=h.recv()
    if not b:continue
    sys.stdout.buffer.write(b);sys.stdout.buffer.flush()
    tail=(tail+b)[-len(PROMPT):]
    if tail==PROMPT.encode('ascii'):ready.set()
   except Exception as e:fault.append(e);ready.set();return
 th=threading.Thread(target=reader,daemon=True);th.start()
 running=False
 try:
  for line in sys.stdin:
   if fault:raise fault[0]
   line=line.rstrip('\r\n')
   if line==':quit':break
   if ready.is_set():running=False
   ready.clear()
   h.line(line)
   if line==':run':running=True
   elif not running:
    if not ready.wait(timeout):raise TimeoutError('No prompt after source input')
  if running and not ready.is_set():
   if not ready.wait(min(timeout,2)):print('\n[guest may still be waiting for input]',file=sys.stderr)
  if fault:raise fault[0]
 finally:
  stop.set();th.join(2)
 return 0
def main():
 ap=argparse.ArgumentParser();ap.add_argument('path');ap.add_argument('--mode',choices=['terminal','suite'],default='terminal');ap.add_argument('--label',default='littlec-01');ap.add_argument('--timeout',type=float,default=20);args=ap.parse_args()
 if not re.fullmatch(r'[\w-]+',args.label):raise ValueError('Invalid evidence label')
 h=Hid(args.path)
 try:
  answer=verify(h,args.timeout);sys.stdout.buffer.write(answer);sys.stdout.buffer.flush()
  return terminal(h,args.timeout) if args.mode=='terminal' else run_suite(h,args.label,args.timeout)
 finally:h.close()
if __name__=='__main__':sys.exit(main())
