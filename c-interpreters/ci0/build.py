"""Build native MCS-51 code on Windows. No flashing or USB access."""
from pathlib import Path
import os, subprocess, hashlib
root=Path(__file__).resolve().parent
b=Path(os.environ["SDCC_BIN"])
subprocess.run([__import__('sys').executable,str(root/'generate.py')],check=True)
basic=Path(os.environ["AI8051U_BASIC52"])
os.environ['PATH']=str(b)+os.pathsep+os.environ['PATH']
out=root/(__import__('sys').argv[1] if len(__import__('sys').argv)>1 else 'out');out.mkdir(exist_ok=True)
flags=['sdcc','-mmcs51','--model-large','--opt-code-size','--std-sdcc99','-I'+str(basic/'vendor'),'-I'+str(basic/'src')]
for unit in ['ci0_port','usb']:
 subprocess.run(flags+['-c',str(root/(unit+'.c')),'-o',unit+'.rel'],cwd=out,check=True)
subprocess.run(flags+['--iram-size','256','--xram-loc','0x0001','--xram-size','0x7fff','--code-size','0xfc00','-L'+str(basic/'vendor'),'-lUSB_HID_SDCC','usb.rel','ci0_port.rel','-o','ci0.hex'],cwd=out,check=True)
f=out/'ci0.hex'
print('sha256',hashlib.sha256(f.read_bytes()).hexdigest());print((out/'ci0.mem').read_text())
