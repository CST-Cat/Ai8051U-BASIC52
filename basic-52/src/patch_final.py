from pathlib import Path
root=Path(__file__).resolve().parent.parent
b=bytearray((root/'build/basic_iram.bin').read_bytes())
assert b[0x67e:0x687]==bytes.fromhex('301202c2aa53222032')
b[0x686]=0x22
(root/'build/basic_final.bin').write_bytes(b)
rows=[]
for a in range(0,len(b),16):
 data=b[a:a+16]
 if all(x==255 for x in data):continue
 r=bytes([len(data),a>>8,a&255,0])+data
 rows.append(':'+(r+bytes([-sum(r)&255])).hex().upper())
rows.append(':00000001FF')
(root/'build/basic_final.hex').write_text('\n'.join(rows)+'\n')
print('BUILD-ONLY pre-clock BASIC-52 baseline; do not flash',len(b))

