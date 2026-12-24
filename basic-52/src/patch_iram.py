from pathlib import Path
root=Path(__file__).resolve().parent.parent
b=bytearray((root/'build'/'basic_wait.bin').read_bytes())
a=0x03b5; n=0x03c9-a
assert b[a:a+4]==bytes.fromhex('908000e0')
# Internal RAM-only system; replace nonexistent external ROM header with no-program defaults.
data=bytes.fromhex('7545cf7fcb7548007549007b007900d30203c9')
assert len(data)<=n
b[a:a+n]=data+b'\x00'*(n-len(data))
(root/'build'/'basic_iram.bin').write_bytes(b)
rows=[]
for a in range(0,len(b),16):
 data=b[a:a+16]
 if all(x==255 for x in data):continue
 r=bytes([len(data),a>>8,a&255,0])+data
 rows.append(':'+(r+bytes([-sum(r)&255])).hex().upper())
rows.append(':00000001FF')
(root/'build'/'basic_iram.hex').write_text('\n'.join(rows)+'\n')
print('BUILD-ONLY internal memory patch; do not flash',len(b))
