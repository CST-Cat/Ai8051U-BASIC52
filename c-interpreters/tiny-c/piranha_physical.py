from pathlib import Path
import json,hashlib,subprocess,sys,time,re,zipfile
r=Path(__file__).resolve().parent; o=r/'out'
devs=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',r"""@((Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*')).InstanceId"""],capture_output=True,check=True).stdout.decode('ascii','ignore').splitlines()
devs=[v.strip() for v in devs if 'VID_34BF&PID_FF01' in v]
assert len(devs)==1,devs
sys.argv.insert(1,r'\\?\\'[:-1]+devs[0].replace('\\','#')+'#{4d1e55b2-f16f-11cf-88cb-001111000030}')
import hidio
def exchange(s,t=20):
 raw=(s+'\r').encode('ascii')
 for i in range(0,len(raw),63):hidio.send(raw[i:i+63])
 until=time.monotonic()+t; out=b''
 while time.monotonic()<until:
  out+=hidio.recv()
  if out.endswith(b'tc> '):return out[:-4].decode('ascii','backslashreplace')
 raise TimeoutError(repr(out[-200:]))
def load(s):
 exchange(':new')
 for ln in s.splitlines():
  if ln:
   assert len(ln)<160,ln
   v=exchange('+'+ln.expandtabs(4))
   if 'ADDED' not in v:raise RuntimeError(v)
def verify(name,src,cmd,want):
 load(src)
 resp=exchange(cmd,40)
 ix=0;success='DONE ' in resp and not re.search(r'DONE \d+',resp)
 for marker in want:
  j=resp.find(marker,ix)
  if j<0: success=False;break
  ix=j+len(marker)
 z={'case':name,'source_sha256':hashlib.sha256(src.encode()).hexdigest(),'response':resp,'expected_markers':want,'passed':success}
 reports.append(z);print(name,success,repr(resp[-500:]),flush=True)
 (o/'author-programs-physical.json').write_text(json.dumps(reports,indent=2))
 return success

import piranha_test
try:
 first=exchange('');assert 'tiny-c 1978 / Gibson-Guthery 1.0' in first or '+source line' in exchange(':help')
 load(piranha_test.src)
 actual=exchange(':run\r'+piranha_test.input_text.replace('\n','\r'),180)
 expected=(o/'piranha-offline-16bit.txt').read_text()
 norm=lambda s:' '.join(s.split())
 ok=norm(actual)==norm(expected)
 (o/'piranha-physical.json').write_text(json.dumps({'actual':actual,'offline_transcript_match':ok,'historical_score':995,'original_author_2017_score':970,'program_sha256':hashlib.sha256((o/'TinyC1978.hex').read_bytes()).hexdigest(),'full_game_completed':('Your score is 995' in actual and 'DONE ' in actual)},indent=2))
 print('PIRANHA_PHYSICAL',ok,repr(actual[-500:]),flush=True)
 assert ok
 exchange(':new')
finally:hidio.k.CloseHandle(hidio.h)
