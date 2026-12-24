from pathlib import Path
import sys,subprocess,ctypes,time,json,hashlib,struct,re
base=Path(__file__).resolve().parent/'out'
name=sys.argv[1];root=base/name;assert name in ('tiny','little','ci0')
raw=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',r"@((Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*')).InstanceId"],capture_output=True,check=True).stdout
dev=[x.strip() for x in raw.decode('ascii','ignore').splitlines() if 'VID_34BF&PID_FF01' in x]
assert len(dev)==1,dev
path='\\\\?\\'+dev[0].replace('\\','#')+'#{4d1e55b2-f16f-11cf-88cb-001111000030}'
sys.path.insert(0,str(base.parent.parent/'ci0'));sys.argv.insert(1,path)
import hid_io as hidio
manifest=json.loads((root/'out/release.json').read_text())
assert hashlib.sha256((root/'out/ClockAudit.hex').read_bytes()).hexdigest()==manifest['sha256']
prompt={'tiny':b'tc> ','little':b'lc> ','ci0':b'ci0> '}[name]
def line(s,t=180):
 raw=(s+'\r').encode('ascii')
 for i in range(0,len(raw),63):hidio.send(raw[i:i+63])
 end=time.monotonic()+t;out=b''
 while time.monotonic()<end:
  out+=hidio.recv()
  if out.endswith(prompt):return out[:-len(prompt)].decode('ascii').replace('\r\n','\n').replace('\r','')
 raise TimeoutError((s,out[-120:]))
def sample():
 packet=ctypes.create_string_buffer(bytes([0,0])+b'CLK1'+bytes(59),65)
 t0=time.perf_counter_ns()
 assert hidio.io(hidio.k.WriteFile,packet,2000)==65
 end=time.monotonic()+4
 while time.monotonic()<end:
  q=ctypes.create_string_buffer(65)
  n=hidio.io(hidio.k.ReadFile,q,200)
  if not n:continue
  t1=time.perf_counter_ns();raw=q.raw[:n]
  assert raw[1:6]==b'\x00CLK1',(n,raw.hex())
  div=raw[6];ticks,period=struct.unpack('<HH',raw[7:11]);ie,tcon,auxr,tmod,div0=raw[11:16]
  return dict(qpc_ns=(t0+t1)//2,rtt_ms=(t1-t0)/1e6,clkdiv=div,initial_div=div0,ticks=ticks,period=period,ie=ie,tcon=tcon,auxr=auxr,tmod=tmod,report=raw.hex())
 raise TimeoutError('native diagnostic response not returned')
def grade(label,a,b,output):
 dt=(b['qpc_ns']-a['qpc_ns'])/1e9;ticks=(b['ticks']-a['ticks'])&65535
 for s in (a,b):
  assert s['clkdiv'] in (0,1,2) and s['clkdiv']==s['initial_div']
  assert s['ie']&0x82==0x82 and s['tcon']&0x10 and not s['auxr']&0x80 and not s['tmod']&15,s
 assert a['period']==b['period'] and a['clkdiv']==b['clkdiv']
 expected_hz=20000000 if a['clkdiv']==2 else 40000000
 assert a['period']==(8333 if a['clkdiv']==2 else 16667)
 guest=ticks*a['period']*12/expected_hz;error=(guest/dt-1)*100
 return dict(segment=label,start=a,end=b,ticks_delta=ticks,host_seconds=dt,board_seconds=guest,error_percent=error,estimated_cpu_hz=ticks*a['period']*12/dt,expected_cpu_hz=expected_hz,host_rtt_bound_ms=(a['rtt_ms']+b['rtt_ms'])/2,guest_output=output,passed=abs(error)<=1.0 and dt>=2)
try:
 hello=line('')
 helpout=line('.help' if name=='ci0' else ':help')
 if name=='ci0':assert 'Enter C source, .run' in helpout
 elif name=='little':assert 'Little C 1989' in hello+helpout
 else:assert '+source line' in helpout
 records=[]
 a=sample();time.sleep(5.25);b=sample();records.append(grade('USB-idle',a,b,''))
 if name=='ci0':
  src=(base.parent.parent/'ci0/upstream/test/test4-recursive.c').read_text()
  line('.new')
  for l in src.splitlines():line(l)
  cmd='.run 20';want=lambda s:'6765\nreturn 0\n' in s
 elif name=='little':
  line(':new');line('main(){ int i,s; s=0; for(i=0;i<12000;i=i+1){s=s+1;} return s; }')
  cmd=':run';want=lambda s:re.search(r'=>\s*12000\s*$',s)!=None
 else:
  line(':new')
  cmd='int k;k=0;while(k<12000)[k=k+1];pn k';want=lambda s:' 12000' in s and 'DONE ' in s
 a=sample();answer=line(cmd,175);b=sample()
 assert want(answer),(cmd,answer[-250:])
 records.append(grade('interpreter-computation',a,b,answer))
 report=dict(identity=name,firmware_sha256=manifest['sha256'],original_sha256=manifest['original_sha256'],native_timer='STC Timer0 mode0 16-bit autoreload /12T, ISR ticks; QPC Windows perf_counter_ns',records=records,pass_all=all(x['passed'] for x in records))
 (root/'out/clock-physical.json').write_text(json.dumps(report,indent=2),encoding='utf8')
 for x in records:print(name,x['segment'],x['host_seconds'],x['board_seconds'],x['error_percent'],'CLKDIV',x['start']['clkdiv'],'IE',hex(x['start']['ie']), 'estimated Hz',x['estimated_cpu_hz'],x['passed'],flush=True)
 assert report['pass_all'],report
finally:hidio.k.CloseHandle(hidio.h)
