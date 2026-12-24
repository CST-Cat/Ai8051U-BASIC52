"""Reproducible board-native build; no USB write / flash operations."""
from pathlib import Path
import subprocess as S,sys,os,hashlib,re,json
p=Path(__file__).resolve().parent;b=Path(os.environ["SDCC_BIN"]);basic=Path(os.environ["AI8051U_BASIC52"]);o=p/(sys.argv[1] if len(sys.argv)>1 else 'out');o.mkdir(exist_ok=True)
os.environ['PATH']=str(b)+os.pathsep+os.environ['PATH'];S.run([sys.executable,str(p/'port.py')],cwd=p,check=True)
flags=[str(b/'sdcc.exe'),'-mmcs51','--model-large','--opt-code-size','--std-sdcc99','-I'+str(basic/'vendor'),'-I'+str(basic/'src')]
for unit in ['little-port','usb']:S.run(flags+['-c',str(p/(unit+'.c')),'-o',unit+'.rel'],cwd=o,check=True)
S.run(flags+['--iram-size','256','--xram-loc','1','--xram-size','0x7fff','--code-size','0xfc00','-L'+str(basic/'vendor'),'-lUSB_HID_SDCC','usb.rel','little-port.rel','-o','LittleC.hex'],cwd=o,check=True)
f=o/'LittleC.hex';print((o/'LittleC.mem').read_text());print('HEX SHA256',hashlib.sha256(f.read_bytes()).hexdigest())
