from pathlib import Path
import argparse, urllib.request, hashlib, json, html, re
ROOT=Path(__file__).resolve().parent
M=json.loads((ROOT/'source-manifest.json').read_text(encoding='utf8'))
def checked(data,want,name):
 got=hashlib.sha256(data).hexdigest()
 if got!=want:raise ValueError(f'{name}: hash mismatch {got}, expected {want}')
 return data
def write(root,name,data,want):
 p=root/name; checked(data,want,name);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():
  checked(p.read_bytes(),want,name)
 else:p.write_bytes(data)
def get(url):
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Ai8051U-source-preparation'}),timeout=30) as resp:return resp.read()
ap=argparse.ArgumentParser(description='Fetch pinned original sources for local study/build; never publish upstream files.')
ap.add_argument('project',choices=['little-c','tiny-c','ci0','all']); args=ap.parse_args()
for name,d in M.items():
 if args.project not in ('all',name):continue
 dest=ROOT/name/'upstream';dest.mkdir(parents=True,exist_ok=True)
 if name=='little-c':
  raw=get(d['article']);write(dest,'article.htm',raw,d['files']['article.htm'])
  text=raw.decode('utf-8').replace('\r\n','\n').replace('\r','\n')
  blocks=re.findall(r'<PRE[^>]*>(.*?)</PRE>',text,re.I|re.S)
  for i,file in zip(range(9,13),['parser.c','littlec.c','lclib.c','demo.lc']):
   listing=html.unescape(re.sub(r'<[^>]+>','',blocks[i])).strip('\n')+'\n'
   write(dest,file,listing.replace('\n','\r\n').encode(),d['files'][file])
 else:
  for file,h in d['files'].items():
   remote=d.get('urls',{}).get(file,d['base']+file)
   write(dest,file,get(remote),h)
 print(name,'verified original input files in ignored upstream/; no derived image published.')
