"""Direct physical Ai8051U USB HID client. Host never interprets tiny-c."""
from pathlib import Path
import sys,time,json
import hidio
from cases import cases,test
r=Path(__file__).resolve().parent; prompt=b'tc> '
def line(s,timeout=16):
 if '\n' in s:raise ValueError('One source line at a time.')
 b=s.encode('ascii')+b'\r'
 for i in range(0,len(b),63):hidio.send(b[i:i+63])
 answer=b'';until=time.monotonic()+timeout
 while time.monotonic()<until:
  answer+=hidio.recv()
  if answer.endswith(prompt):return answer.decode('ascii','backslashreplace')
 raise TimeoutError(repr(answer))
def identify():
 first=line('')
 if 'tiny-c 1978 / Gibson-Guthery 1.0' in first:return first
 helptext=line(':help')
 if '+source line' not in helptext or 'expression as [statement]' not in helptext:raise RuntimeError('Not 1978 tiny-c; no state changed.')
 return first+helptext
try:
 banner=identify()
 if '--test' in sys.argv:
  answers=[]
  for name,ls,want in cases():
   for src in ls:out=line(src)
   out=out[:-len(prompt)];ok=test(out,want)
   answers.append({'name':name,'commands':ls,'reply':out,'pass':ok});print(name,ok,repr(out),flush=True)
   (r/'out/hardware-tests.json').write_text(json.dumps({'transport':'actual HID','identity':banner,'cases':answers},indent=2))
   if not ok:raise AssertionError((name,want,out))
  line(':new');print('PASS',len(answers),'physical Ai8051U cases. User RAM emptied after acceptance.')
 else:
  print(banner,end='',flush=True)
  # Read and print the board concurrently: getchar/gc/gn can request more keyboard input before a prompt.
  import threading
  done=threading.Event()
  def output():
   while not done.is_set():
    chunk=hidio.recv()
    if chunk:sys.stdout.buffer.write(chunk);sys.stdout.buffer.flush()
  th=threading.Thread(target=output,daemon=True);th.start()
  try:
   for s in sys.stdin:
    s=s.rstrip('\r\n')
    if s=='.exit':break
    b=s.encode('ascii')+b'\r'
    for i in range(0,len(b),63):hidio.send(b[i:i+63])
  finally:done.set();th.join(1)
finally:hidio.k.CloseHandle(hidio.h)
