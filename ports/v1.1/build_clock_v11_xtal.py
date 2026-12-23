#!/usr/bin/env python3
"""Build the separate native V1.1 safety + Timer0 wall clock image (no flashing)."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
import build_v11 as base

HERE = Path(__file__).resolve().parent
SAFETY = HERE / 'build-safety'
OUT = HERE / 'build-clock-xtal'
SRC = HERE / 'clock_v11.a51'
STEM = 'ai8051u-basic52-v1.1-safety-clock-xtal'
HEX_SHA = 'f303efb0a4627e368a71a725c275b4cc95aeeb6aa664ea4ef3ce420d3fa3a8c0'
BIN_SHA = 'f8317e47cf3ce7c7a3d19ae43de02c41bed6c01ea2dc005c5142421584c4005c'
BASE = 'ai8051u-basic52-v1.1-safety'

def jump(dest):
    return b'\x02' + dest.to_bytes(2,'big')
def call(dest):
    return b'\x12' + dest.to_bytes(2,'big')

def assembled():
    asem = HERE.parent / 'tools/asem5113/ASEMW.EXE'
    with TemporaryDirectory(prefix='v11-clock-asem-', dir=HERE) as p:
        p = Path(p)
        out, lst = p/'clock.hex', p/'clock.lst'
        r = subprocess.run([str(asem),str(SRC),str(out),str(lst)],cwd=HERE,capture_output=True)
        if r.returncode:
            sys.stderr.buffer.write(r.stdout+r.stderr)
            r.check_returncode()
        data = out.read_bytes()
        return data

def build(clock_hex):
    raw = base.verified(SAFETY/(BASE+'.hex'),HEX_SHA)
    orig = base.verified(SAFETY/(BASE+'.bin'),BIN_SHA)
    mem = base.ihex(raw)
    code = base.ihex(clock_hex)
    base.require(base.span(mem,0,len(orig))==orig,'wrong safety HEX/BIN pair')
    base.require(code and min(code) == 0x3400 and max(code) == 0x368B and not set(code)&set(mem),
                 'clock code outside reserved blank region or overlaps safety firmware')
    for a in (0x3400,0x3460,0x3500,0x3540,0x3560,0x35A0,0x35C0,0x3600,0x3610,0x3620,0x3630,0x3660):
        base.require(a in code, f'missing clock entry {a:04X}')
    mem.update(code)
    changes = []
    def patch(a,old,new,name):
        if isinstance(new,bytes):
            new=new.hex()
        base.update(mem,a,old,new,name)
        changes.append(dict(address=f'{a:04X}',before=old,after=new,intent=name))
    patch(0x000B,'c0d0202e1002400b',jump(0x3400)+b'\x22'*5,'owner-independent Timer0 IRQ/RETI')
    patch(0x07E9,'e548a949',jump(0x35A0)+b'\x22','existing TIME comparison uses shared snapshot')
    patch(0x08D7,'a2afc2af8b48894992af22',jump(0x3560)+b'\x22'*8,'TIME assignment atomically resets the fraction')
    patch(0x1642,'9017e0',call(0x3660),'nominal hardware XTAL default, not a source to drive TIMER0')
    # AXTAL0/cold entry already pushes one float; assignment also supplies one.
    # The obsolete old PTIME (0.0041675) conversion uses unsigned 16-bit IFIX:
    # even 20 MHz generates 83,350, fails, and never writes CXTAL. The three
    # precomputed legacy programmer/Timer0 fields have no live consumers here.
    # Continue at the original MOV R3/R1,#CXTAL and POPAS to retain its format.
    patch(0x1647,'91159117',jump(0x1669)+b'\x22','skip obsolete Intel PROM/Timer0 timing, save the real XTAL as float')
    patch(0x1720,'a2afc2afc047aa48e54992af',jump(0x3540)+b'\x22'*9,'existing BASIC seconds/fraction formatting')
    patch(0x1914,'c2a9c22e500a5389f0d22e43a882d28c22',jump(0x3460)+b'\x22'*14,'CLOCK parser kept; 16-bit autoreload TR0 control')
    patch(0x3014,'020387',jump(0x35C0),'after last USB boot report, clear independent clock state')
    for a,old,dest,name in ((0x314F,'d2af12833c',0x3600,'PUT'),(0x324A,'d2af128314',0x3610,'GET'),(0x334A,'d2af1282ec',0x3620,'READY')):
        patch(a,old,call(dest)+b'\xC2\xAF','enable ET0 during the original SDK '+name+' only if CLOCK active')

    image=base.span(mem,0,len(orig))
    observed={a for a,(x,y) in enumerate(zip(orig,image)) if x!=y}
    allowed=set(code)
    for p in changes:
        a=int(p['address'],16)
        allowed.update(range(a,a+len(bytes.fromhex(p['before']))))
    base.require(observed<=allowed,'a change escaped the reviewed clock segments')
    base.require(image[0x8000:]==orig[0x8000:] and image[0x00CB:0x00CE]==jump(0x8524),
                 'USB SDK payload, descriptor or vector changed')
    base.require(image[0x5000:0x51EB]==orig[0x5000:0x51EB],
                 'V1.1 preserved tables, boot wait or EPROM/Timer2 gates changed')
    base.require(image[0x1642:0x1649].startswith(call(0x3660)+bytes.fromhex('911e')) and
                 image[0x1647:0x164A]==jump(0x1669) and image[0x1669:0x1670]==bytes.fromhex('7b017913020fd6'),
                 'XTAL must push once and preserve original CXTAL float storage')
    base.require(image[0x0390:0x0393]==b'\0'*3 and image[0x03F1:0x03F4]==bytes.fromhex('bb6fef'),
                 'original P5 startup protection or BASIC/XRAM boundary changed')
    for a, dest in ((0x3600,0x833C),(0x3610,0x8314),(0x3620,0x82EC)):
        base.require(image[a:a+6]==call(0x3630)+jump(dest),'SDK call no longer returns into the same owner wrapper')
    base.require(image[0x3630:0x3647]==bytes.fromhex('c0e0c082c083907277e06002d2a9d083d082d0e0d2af22'),
                 'conditional interrupt enable or SDK ABI changed')
    base.require(bytes.fromhex('908000') not in image[0x3400:0x368C] and
                 image[0x3680:0x368C]==bytes.fromhex('880000000040880000000020'),
                 'clock code accesses USB CODE/payload or XTAL constants changed')
    for reload,hz in ((0xBEE5,40000000),(0xDF73,20000000)):
        base.require(abs(200*12*(65536-reload)/hz-1)<0.0001,'unexpected reload tick math')
    base.require(bytes.fromhex('758a73758cdf') in image[0x3460:0x3500] and
                 bytes.fromhex('758ae5758cbe') in image[0x3460:0x3500],
                 'verified Timer0 reload constant bytes changed')
    result=base.ashex(image)
    recon=base.ihex(result)
    base.require(base.span(recon,0,len(image))==image and max(recon)==max(mem),'Intel HEX roundtrip mismatch')
    OUT.mkdir(exist_ok=True)
    (OUT/(STEM+'.bin')).write_bytes(image)
    (OUT/(STEM+'.hex')).write_bytes(result)
    (OUT/'clock-assembled.hex').write_bytes(clock_hex)
    report={
      'firmware':'V1.1 safety / clock variant, native Ai8051U with USB HID',
      'sha256_hex':base.digest(result),'sha256_bin':base.digest(image),
      'original_safety_sha256_hex':HEX_SHA,'clock_source_sha256':base.digest(SRC.read_bytes()),
      'flash_bytes':len(image),'changed_bytes':len(observed),'usb_isr':'8524',
      'timer0':'12T 16-bit autoreload with prescaler zero: BEE5 nominal 40 MHz, DF73 nominal 20 MHz',
      'clock_state_xram':'7272 (captured divider), 7274..7277 (fraction, seconds, enable)',
      'xtal': 'nominal SDK clock divider; no obsolete 16-bit PROM timing conversion',
      'patches':changes,'hardware_test':False}
    (OUT/'verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    base.verified(SAFETY/(BASE+'.hex'),HEX_SHA)
    print(f'HEX {OUT/(STEM+".hex")}\nSHA-256 {report["sha256_hex"]}\nBIN SHA-256 {report["sha256_bin"]}')
    print('PASS: safety input pins, three USB routes, SDK identity, clock reloads, HEX checksums/roundtrip')

if __name__ == '__main__':
    build(assembled())
