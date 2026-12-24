from pathlib import Path
import sys,os,subprocess,hashlib,json
r=Path(__file__).resolve().parent; out=r/'out';out.mkdir(exist_ok=True)
base=Path(os.environ['AI8051U_BASIC52']);tools=Path(os.environ['SDCC_BIN'])
os.environ['PATH']=str(tools)+os.pathsep+os.environ['PATH']
def go(args,cwd=out):subprocess.run(args,cwd=cwd,check=True)
(r/'stdio.inc').write_text('\n'.join(json.dumps(z.strip()+'\r') for z in (r/'stdio.tc').read_text().splitlines() if z and not z.startswith('/*')));go([sys.executable,'lower.py','--prepare'],r)
p=(r.parent/'shared/usb-template.c').read_text().replace('static unsigned char getch(void)','unsigned char inputio(void)').replace('getch()','inputio()')
p=p.replace('void main(void){','unsigned char readyio(void){if(!bUsbOutReady)return 0;if(rp)return UsbOutBuffer[rp];return UsbOutBuffer[0]?UsbOutBuffer[1]:0;}\nvoid main(void){')
# A synchronous input read must flush all pending board output before blocking.
p=p.replace('unsigned char inputio(void){','unsigned char inputio(void){flushusb();')
(out/'usb.c').write_text(p)
f=['sdcc','-mmcs51','--model-large','--opt-code-size','--std-sdcc99','-I'+str(base/'vendor'),'-I'+str(base/'src'),'-I'+str(r)]
for n in ['usb','monitor']:go(f+['-c',str((out if n=='usb' else r)/(n+'.c')),'-o',n+'.rel'])
go(f+['--xram-loc','0x6500','--xram-size','0x1b00','--code-size','0x3000','--iram-size','256','-L'+str(base/'vendor'),'-lUSB_HID_SDCC','usb.rel','monitor.rel','-o','host.ihx'])
go([sys.executable,'lower.py'],r)
def parse(p):
    m={}
    for line in p.read_text().splitlines():
        b=bytes.fromhex(line[1:]);assert len(b)==b[0]+5 and sum(b)%256==0
        if b[3]==1:break
        assert b[3]==0
        a=int.from_bytes(b[1:3],'big')
        for i,v in enumerate(b[4:-1]):assert a+i not in m;m[a+i]=v
    return m
low=parse(out/'host.ihx');high=parse(out/'native.hex')
assert min(high)==0x3000 and max(low)<0x3000 and not low.keys()&high.keys()
p=out/'TinyC1978.hex';p.write_text('\n'.join((out/'host.ihx').read_text().splitlines()[:-1]+(out/'native.hex').read_text().splitlines())+'\n')
assert parse(p)==dict(low,**{})|high
print('image bytes',len(low)+len(high),'host',len(low),'native region',len(high),'last',hex(max(high)),'sha256',hashlib.sha256(p.read_bytes()).hexdigest())
