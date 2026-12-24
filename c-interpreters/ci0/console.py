"""Transport only; all source parsing, bytecode generation and VM execution occur on the board."""
import sys,time,json,hashlib
from pathlib import Path
import hidio
from verify import cases,match
import re
root=Path(__file__).resolve().parent
def line(txt,t=18):
 raw=txt.encode('ascii')+b'\r'
 for i in range(0,len(raw),63):hidio.send(raw[i:i+63])
 end=time.monotonic()+t;out=bytearray()
 while time.monotonic()<end:
  out.extend(hidio.recv())
  if out.endswith(b'ci0> '):return bytes(out[:-5]).decode('ascii').replace('\r','')
 raise TimeoutError((txt,bytes(out)))
try:
 banner=line('')
 if 'ci0 / Ai8051U' not in banner:
  if 'Enter C source, .run' not in line('.help'):raise RuntimeError('wrong board firmware')
 if '--test' in sys.argv:
  results=[]
  for name,src,arg,expected in cases():
   line('.new')
   for source_line in src.splitlines():line(source_line)
   result=line('.run '+arg)
   assert match(result,expected),(name,result,expected)
   results.append(dict(case=name,argument=arg,expected=expected,actual=result,passed=True))
   print('PASS',name,repr(result),flush=True)
  readme=[]
  ref=root/'out/readme-tests/reference'
  extra=[('readme-code','test1-calc.c','.code',''),('readme-trace','test2-while.c','.trace',''),('readme-recursive20','test4-recursive.c','','20'),('source-token-flag','test0-hello.c','.token','')]
  for name,file,mode,arg in extra:
   src=(root/'upstream/test'/file).read_text()
   line('.new')
   for source_line in src.splitlines():line(source_line)
   if mode:line(mode)
   started=time.monotonic()
   result=line('.run '+arg, t=180 if arg=='20' else 25)
   elapsed=time.monotonic()-started
   if mode:line(mode)
   expected=(ref/(name+'.txt')).read_text(encoding='ascii')
   readme.append(dict(case=name,file=file,options=mode,argument=arg,expected=expected,actual=result,seconds=elapsed,passed=result==expected))
   (root/'out'/'readme-hardware-test.json').write_text(json.dumps(readme,indent=2),encoding='utf8')
   assert result==expected,(name,repr(result),repr(expected))
   print('PASS',name,'exact upstream stdout plus status',elapsed,'seconds',flush=True)
  line('.new')
  (root/'out'/'hardware-test.json').write_text(json.dumps({'transport':'Windows USB HID, normal ci0.ps1 launcher','sha256':hashlib.sha256((root/'out/ci0.hex').read_bytes()).hexdigest(),'board':'Ai8051U-34K64','banner':banner,'cases':results},indent=2),encoding='utf8')
  print(len(results),'physical tests passed')
 else:
  print(banner,end='');print('ci0> ',end='',flush=True)
  for raw in sys.stdin:
   src=raw.rstrip('\r\n')
   if src=='.exit':break
   print(line(src),end='');print('ci0> ',end='',flush=True)
finally:hidio.k.CloseHandle(hidio.h)
