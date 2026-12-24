"""Local-only verification of the original 1978 manual Figures 4-1 and 4-2.
Do not redistribute original program listing or raw transcripts from this local directory."""
from pathlib import Path
import hashlib,json,re,zipfile,sys
r=Path(__file__).resolve().parent; o=r/'out'
u=r/'upstream'
optional=(u/'figure-4-1-transcript.tc').read_text()
tape=zipfile.ZipFile(u/'original-1978-tape.zip').read('pps.txt').decode('ascii').replace('\r','\n')
movebl=re.search(r'(?ms)^movebl char.*?(?=^\w)',tape).group()
rng=(u/'manual-figure-1-1-random.tc').read_text()
morse=(u/'figure-4-2-logic-transcript.tc').read_text()
adapter="""dot [putchar '.']
dash [putchar '-']
pause []
"""
optional_harness="""main [
 int v(0),n
 char a(16),b(16)
 ps "H=";n=htoi("  1A2g",v);pn n;pn v(0)
 n=htoi("  Z",v);pn n;pn v(0)
 n=htoi("FF!",v);pn n;pn v(0)
 ps "|B=";pn blanks("   a");pn blanks("");pn blanks("a")
 ps "|C=";pn ceq("foo","foobar");pn ceq("abc","ab")
 pn ceq("","x");pn ceq("x","y")
 ps "|HEX=";itoh(6699,b);ps b;ps "/";itoh(0,b);ps b
 ps "/";itoh(32767,b);ps b
 ps "|DEC=";pn itoa(-1234,b);ps b;ps "/"
 pn itoa(32767,b);ps b;ps "/";pn itoa(0,b);putchar b(0)
 ps "|MOVE=";a="abcdef";moven(a,b,6);b(6)=0;ps b
 moven(a,a+2,4);ps "/";ps a
 moven(a+2,a,4);ps "/";ps a
 moven("zz",a,0);ps "/";ps a
 ps "|END"
]
"""
morse_harness="""main [
 char c
 SPEED=1
 c='a'
 while(c<='z')[
  putchar c;putchar ':';letter c;putchar '|'
  c=c+1
 ]
 ps "MSG:";morse "sos";ps "|SPACE:"
 letter ' ';letter 'A';ps "|END"
]
"""
practice_harness="""main [
 practice
 ps "|END"
]
"""
codes=['.-','-...','-.-.','-..','.','..-.','--.','....','..','.---','-.-','.-..','--','-.','---','.--.','--.-','.-.','...','-','..-','...-','.--','-..-','-.--','--..']
mph=''.join(chr(97+i)+':'+s+'|' for i,s in enumerate(codes))+'MSG:...---...|SPACE:|END'
cases=[
 ('optional-figure4-1',optional+movebl+optional_harness,':run','H= 5 418 2 0 2 255|B= 3 0 0|C= 1 0 1 0|HEX=1A2B/0000/7FFF|DEC= 5-1234/ 532767/ 10|MOVE=abcdef/ababcd/abcdcd/abcdcd|END'),
 ('morse-figure4-2-all-letters',morse+adapter+rng+morse_harness,':run',mph),
 ('morse-figure4-2-practice',morse+adapter+rng+practice_harness,':run\r3\r2\r1\r7','how many lettershow many repeatsspeedseed--.--.g --.---.-q ------o |END')
]
def verdict(s,want):
 return want in s and 'DONE ' in s and not re.search(r'DONE \d+',s)
def digest(s):return hashlib.sha256(s.encode('ascii')).hexdigest()
def off():
 import offline
 results=[]
 for name,src,cmd,want in cases:
  lines=[':new']+['+'+l for l in src.splitlines() if l.strip()]+[cmd]
  assert len(src)<6144 and all(len(l)<160 for l in src.splitlines())
  raw=offline.run(lines,100000000)
  resp=raw.split('tc> ')[-2]
  ok=verdict(resp,want)
  results.append({'case':name,'source_sha256':digest(src),'expected':want,'response':resp,'passed':ok})
  print(name,ok,repr(resp[-1500:]),flush=True)
  (o/'manual-figures-offline.json').write_text(json.dumps(results,indent=2))
 if not all(x['passed'] for x in results):raise SystemExit(1)
def physical():
 import subprocess,time
 devs=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',r"""@((Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'HID\VID_34BF&PID_FF01*')).InstanceId"""],capture_output=True,check=True).stdout.decode('ascii','ignore').splitlines()
 devs=[d.strip() for d in devs if 'VID_34BF&PID_FF01' in d]
 assert len(devs)==1,devs
 sys.argv.insert(1,r'\\?\\'[:-1]+devs[0].replace('\\','#')+'#{4d1e55b2-f16f-11cf-88cb-001111000030}')
 import hid_io
 def exchange(s,t=20):
  raw=(s+'\r').encode('ascii')
  for i in range(0,len(raw),63):hid_io.send(raw[i:i+63])
  end=time.monotonic()+t;v=b''
  while time.monotonic()<end:
   v+=hid_io.recv()
   if v.endswith(b'tc> '):return v[:-4].decode('ascii','backslashreplace')
  raise TimeoutError(repr(v[-200:]))
 results=[]
 try:
  first=exchange(''); assert 'tiny-c 1978 / Gibson-Guthery 1.0' in first or '+source line' in exchange(':help')
  for name,src,cmd,want in cases:
   exchange(':new')
   for ln in src.splitlines():
    if ln:
     assert 'ADDED' in exchange('+'+ln)
   resp=exchange(cmd,60);ok=verdict(resp,want)
   results.append({'case':name,'source_sha256':digest(src),'expected':want,'response':resp,'passed':ok})
   print(name,ok,repr(resp[-1500:]),flush=True)
   (o/'manual-figures-physical.json').write_text(json.dumps(results,indent=2))
  if not all(x['passed'] for x in results):raise SystemExit(1)
  exchange(':new')
 finally:hid_io.k.CloseHandle(hid_io.h)
if __name__=='__main__':
 (physical if '--physical' in sys.argv else off)()
