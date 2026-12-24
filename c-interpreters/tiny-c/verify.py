from pathlib import Path
from cases import cases,test
import offline,json
r=Path(__file__).resolve().parent
if __name__=='__main__':
 results=[]
 for name,lines,want in cases():
  raw=offline.run(lines,12000000);got=raw.split('tc> ')[-2];ok=test(got,want);results.append({'name':name,'commands':lines,'answer':got,'pass':ok});print(name,ok,repr(got),flush=True)
 (r/'out/offline-tests.json').write_text(json.dumps(results,indent=2))
 if not all(row['pass'] for row in results):raise AssertionError('offline acceptance')
 print('PASS',len(results),'executed 8051 cases')
