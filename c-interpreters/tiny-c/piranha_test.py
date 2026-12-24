from pathlib import Path
import re,hashlib,zipfile,json
r=Path(__file__).resolve().parent
orig=(r/'upstream/SamplePrograms/pf.tc').read_text()
# Strip only outer whitespace on lines and full-line comments, preserving executable text and strings.
def line_normalize(s):
 quote=None
 for i,c in enumerate(s):
  if quote:
   if c==quote and (i==0 or s[i-1]!='\\'):quote=None
  elif c in "\\\"'":quote=c
  elif s[i:i+2] in ('/*','//'):return s[:i].expandtabs(4).strip()
 return s.expandtabs(4).strip()
lines=[v for l in orig.splitlines() if (v:=line_normalize(l))]
# Historical pft wrapper is exact from the 1978 cassette library, and random is from the matching author's later standard library.
tape=zipfile.ZipFile(r/'upstream/original-1978-tape.zip').read('pps.txt').decode('ascii').replace('\r','\n')
pft=next(l for l in tape.splitlines() if l.startswith('pft char'))
lib=(r/'upstream/pps/library.tc').read_text()
random=re.search(r'(?ms)^int seed,last\s*\nrandom int little,big \[.*?^\]',lib).group()
src='\n'.join(lines+[pft]+random.splitlines())+'\n'
assert len(src)<6144 and all(len(l)<160 for l in src.splitlines())
input_text=(r/'upstream/testFiles/input_pf.txt').read_text().strip('\n')
expected=(r/'upstream/testFiles/expected_pf.txt').read_text()
(r/'out/piranha-local-source.tc').write_text(src)
def normalized(s):
 return ' '.join(s.split())
def grade(resp):
 answer=normalized(resp.split('DONE ')[0])
 target=normalized(expected)
 target=target[target.index('seed'):];target=target.removesuffix('done').strip()
 return answer==target,answer,target
if __name__=='__main__':
 import offline
 source=[':new']+['+'+l for l in src.splitlines()]+[':run\r'+input_text.replace('\n','\r')]
 raw=offline.run(source,350000000)
 response=next(x for x in raw.split('tc> ') if 'Your score is 995' in x)
 assert response.count('trip to far shore is complete.')==3 and response.count('trip to near shore is complete.')==2 and 'DONE \r\n' in response
 (r/'out/piranha-offline-16bit.txt').write_text(response,encoding='ascii') 
 ok,got,want=grade(response)
 (r/'out/piranha-offline.json').write_text(json.dumps({'source_sha256':hashlib.sha256(src.encode()).hexdigest(),'original_sha256':hashlib.sha256((r/'upstream/SamplePrograms/pf.tc').read_bytes()).hexdigest(),'actual':response,'expected_transcript_match':ok},indent=2))
 print('PIRANHA_OFFLINE',ok,'response tail',repr(response[-400:]))
 if not ok:
  import difflib
  print('DIFF',''.join(difflib.ndiff(got.split(),want.split()))[:1000])
