"""Shared transport-independent acceptance checks for Little C 1989.
Inputs are handed to guest code; this host never evaluates C."""
from pathlib import Path
import json,re
ROOT=Path(__file__).resolve().parent
IDENTITY='Little C 1989 / Ai8051U 0.1'
PROMPT='lc> '
DIAGNOSTIC=re.compile(r'(?im)\b(?:error|syntax|undefined|unbalanced|division by zero|expected|invalid|missing|overflow|exhausted)\b')
def cases():
 data=json.loads((ROOT/'tests/cases.json').read_text())
 demo=(ROOT/'upstream/demo.lc').read_text()
 for c in data:
  if 'source_range' in c:
   a,b=c['source_range'];c['source']=demo[a:b].strip(chr(10)).splitlines()
 return data
def normalize(s):
 if isinstance(s,bytes):s=s.decode('ascii',errors='replace')
 return s.replace('\r\n','\n').replace('\r','\n')
def commands(c):
 out=[':new']+c['source']
 if c.get('check_list'):out.append(':list')
 out.append(':run')
 if c.get('rerun'):out.append(':run')
 return out
def validate(c,records):
 lines=commands(c)
 if len(records)!=len(lines):return {'ok':False,'why':f'Expected {len(lines)} prompts, got {len(records)}'}
 run_ps=[]
 for command,text in zip(lines,records):
  t=normalize(text)
  if t.startswith(command+'\n'):t=t[len(command)+1:]
  if command==':run':
   run_ps.append(t)
   continue
  if command==':list':
   if not all(line.strip() in t for line in c['source'] if line.strip()):return {'ok':False,'why':'list missing source','actual':t}
  elif DIAGNOSTIC.search(t):return {'ok':False,'why':'unexpected upload/new diagnostic','actual':t}
 if c['diagnostic']:
  t=run_ps[-1]
  return {'ok':bool(DIAGNOSTIC.search(t)) and not re.search(r'=>\s*-?\d+\s*$',t),'actual':t,'why':'expected diagnostic without success marker'}
 for t in run_ps:
  match=re.search(r'=>\s*(-?\d+)\s*$',t)
  if not match:return {'ok':False,'why':'missing success marker','actual':t}
  if c['return'] is not None and int(match[1])!=c['return']:return {'ok':False,'why':'wrong return','expected':c['return'],'actual':t}
  guest=t[:match.start()]
  if 'exact_output' in c and guest not in (c['exact_output'],c['exact_output']+'\n'):
   return {'ok':False,'why':'wrong guest output','expected':c['exact_output'],'actual':guest}
  j=0
  for part in c['contains']:
   k=guest.find(part,j)
   if k<0:return {'ok':False,'why':'missing ordered output','expected':part,'actual':guest}
   j=k+len(part)
 return {'ok':True,'actual':run_ps}
def split_prompts(text):
 t=normalize(text);parts=t.split(PROMPT)
 if parts[-1]:raise ValueError('nonprompt tail '+repr(parts[-1]))
 return parts[:-1]
