from pathlib import Path
root=Path(__file__).resolve().parent.parent
p=root/'build'/'ai8051u-basic52.bin'
b=bytearray(p.read_bytes())
assert b[0x83c2:0x83c5]==bytes.fromhex('023000')
assert b[0x5190:0x5190+12]==b'\xff'*12
# Let the final USB IN report complete before disabling interrupts and switching to BASIC.
b[0x83c2:0x83c5]=bytes.fromhex('025190')
stub=bytes.fromhex('907519e070fd75a07f023000')
b[0x5190:0x5190+len(stub)]=stub
out=root/'build'/'basic_wait.bin';out.write_bytes(b)
lines=[]
for a in range(0,len(b),16):
 data=b[a:a+16]
 if all(x==255 for x in data):continue
 r=bytes([len(data),a>>8,a&255,0])+data
 lines.append(':'+(r+bytes([-sum(r)&255])).hex().upper())
lines.append(':00000001FF')
(root/'build'/'basic_wait.hex').write_text('\n'.join(lines)+'\n')
print('BUILD-ONLY WAIT patch; do not flash',len(b),hex(sum(b)&0xffff))
