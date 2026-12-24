from pathlib import Path
import json,re,subprocess,os,sys
root=Path(__file__).resolve().parent
def cases():
 t=root/'upstream/test'
 upstream=[('test.c','', ['8','return 8']),('test0-hello.c','',['Hello World!','return 0']),('test1-calc.c','',['3','return 3']),('test2-while.c','',['55','return 0']),('test3-function.c','',['35','return 0']),('test4-recursive.c','6',[str(i) for i in [0,1,1,2,3,5,8]]+['return 0']),('test5-err.c','',['error: not found main function']),('test6-compare.c','-17',['return 0']),('test6-compare.c','7',['return 1'])]
 out=[(f+(' '+a if a else ''),(t/f).read_text(),a,e) for f,a,e in upstream]
 for n,src,expect in [
 ('large int','int main(){return 12345*321;}', ['return 3962745']),
 ('global','int g=3; int main(){g=g*3;return g;}',['return 9']),
 ('else','int main(int n){if(n<0)return 7;else return 18;}',['return 18']),
 ('syntax','int main(){return ;@;}',['error:']),
 ('divzero','int main(){return 1/0;}',['error: division by zero']),
 ('recover','int main(){putstr("again");return 17;}',['again','return 17'])]:
  out.append((n,src,'',expect))
 return out
def match(raw,expected):
 lines=[t.strip() for t in raw.replace('\r','').split('\n') if t.strip() and t.strip()!='ci0>']
 return len(lines)==len(expected) and all((a.startswith(e) if e=='error:' else a==e) for a,e in zip(lines,expected))
if __name__=='__main__':
 b=Path(os.environ["SDCC_BIN"]);os.environ['PATH']=str(b)+os.pathsep+os.environ['PATH']
 o=root/'out/tests';o.mkdir(parents=True,exist_ok=True);flags=['sdcc','-mmcs51','--model-large','--opt-code-size','--std-sdcc99']
 selected=cases();sel=sys.argv[1:]; selected=[x for x in selected if not sel or x[0] in sel]
 data=''.join('.new\r'+s.replace('\r','').replace('\n','\r')+'\r.run '+a+'\r' for _,s,a,_ in selected)
 h='#include <stdint.h>\nextern void ci_banner(void);extern void ci_line(char);\nvolatile __xdata __at(0x6200) char capture[5000];volatile __xdata __at(0x7ffe) char done;\nstatic uint16_t j;void outc(char c){if(j<4999)capture[j++]=c;}\nstatic const __code char input[]='+json.dumps(data)+';\nstatic volatile __xdata uint16_t idx;void main(void){j=0;ci_banner();for(idx=0;input[idx];idx++)ci_line(input[idx]);capture[j]=0;done=0x55;for(;;){};}'
 (o/'probe.c').write_text(h);subprocess.run(flags+['-c','probe.c'],check=True,cwd=o)
 subprocess.run(flags+['--iram-size','256','--xram-loc','1','--xram-size','0x61ff','probe.rel',str(root/'out/ci0_port.rel'),'-o','probe.ihx'],check=True,cwd=o)
 r=subprocess.run([str(b/'s51.exe'),'-t','C52','-b','-q','-c','-','probe.ihx'],input='break xram w 0x7ffe\nrun\ndump /h xram 0x6200 0x7587\nquit\n',text=True,capture_output=True,cwd=o,timeout=90)
 log=r.stdout+r.stderr;(o/'sim.log').write_text(log)
 assert 'Event `write\x27 at xram[0x7ffe]' in log or 'Event break' in log,log[:800]
 vals=[]
 for line in log.splitlines():
  m=re.match(r'\s*0x[67][0-9a-fA-F]{3}\s+((?:[0-9a-fA-F]{2}\s+){1,8})',line)
  if m: vals.extend(bytes.fromhex(m[1]))
 res=bytes(vals).split(b'\0')[0].decode('ascii','replace').replace('\r','');(o/'transcript.txt').write_text(res,encoding='utf8')
 print(res)
 parts=res.split('ci0> ');i=1
 for name,src,a,want in selected:
  i+=1+src.count('\n')+1
  actual=parts[i]; assert match(actual,want),(name,actual,want)
  i+=1
 assert len(parts)==i+1
 print('PASS',len(selected),'MCS51: upstream compiler and guest VM executed on s51, not physical USB')
