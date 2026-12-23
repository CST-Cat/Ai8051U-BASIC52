#!/usr/bin/env python3
"""Run native clock/console instruction regressions on the project's actual HEX bytes.

This performs no USB/serial/board I/O. The deterministic MCS-51 interpreter models
clock-divider XFR and accepts explicitly injected IRQs; it does not measure time.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
import sys

PORTS = Path(__file__).resolve().parent
sys.path.insert(0,str(PORTS/'v1.4'))
import test_wall_clock as clock
from audit import at, load_ihex
from test_candidate import MCS51, Pipe

SDK=(0x833c,0x8314,0x82ec)
USB_ISR=b'\x02\x85\x24'

@dataclass(frozen=True)
class Version:
    image: str
    start: int
    get: int
    irq: int
    banner: bytes
    historic_xtal: bool=False

VERSIONS={
    '1.1':Version('v1.1/build-clock-xtal/ai8051u-basic52-v1.1-safety-clock-xtal.hex',0x3000,0x3200,0x3400,b'*MCS-51(tm) BASIC V1.1*'),
    '1.2a':Version('v1.2a/out-clock-native-xtal/Ai8051U-BASIC52-v1.2a-USB-clock-native-xtal.hex',0x3b00,0x3900,0x3c00,b'*MCS-51(tm) BASIC V1.2a*'),
    '1.31':Version('v1.31/out-clock/Ai8051U-BASIC52-v1.31-USB-clock.hex',0x3000,0x3200,0x3c00,b'*MCS-BASIC-52 V1.31*'),
    '1.4':Version('v1.4/out-clock/Ai8051U-BASIC52-v1.4beta4-USB-clock.hex',0x3b00,0x3900,0x3c00,b'*MCS-51(tm) BASIC V1.4.beta4/RD2*'),
}

def verify_irq_preserves(mem,spec):
    """Stress each actual ISR as preempting four register banks in both contexts."""
    for bank in range(4):
        for sdk in (False,True):
            for sec,frac in ((0,0),(27,98),(0xfe,199),(0xff,199),(0xffff,199)):
                c=MCS51(mem,SDK[1] if sdk else 0x27e0)
                c.iram[:]=bytes((131*i+17*bank+frac)&255 for i in range(256))
                c.xram[:]=bytes((73*i+19*bank+frac)&255 for i in range(0x8000))
                for sfr,val in ((0x81,0x95 if sdk else 0x62),(0xa8,0x82),(0x88,0x10),
                                (0xaf,0x91 if sdk else 0x04),(0xba,0xa2 if sdk else 0x22),
                                (0xd0,0xc4|(bank<<3)),(0xe0,0x91+bank),(0xf0,0xc6-bank),(0xe3,0)):
                    c.write(sfr,val)
                c.parity()
                c.dptr=0xeda1+bank
                c.xram[clock.ENABLED]=1
                clock.set_clock(c,sec,frac)
                assert clock.deliver(c,detailed=True)
                assert clock.current(c)==((frac+1)%200,(sec+(frac==199))&65535)
    print("PASS 40 register/stack/IRAM/XRAM ISR preservation and rollover vectors")

def replay(mem,spec,divider,base_hz,reload,extended,issues):
    c=clock.ClockCPU(mem,divider)
    c.pc=spec.start
    p=Pipe(c,SDK)
    p.wait_for_input()
    out=bytes(p.t)
    print(f"cold XFR CLKDIV={divider}: {out!r}")
    if spec.banner not in out or b'READY' not in out or b'ERROR' in out:
        issues.append(f"CLKDIV={divider} cold startup: {out!r}")
    try:
        clock.console_value(p,"XTAL",11059200 if spec.historic_xtal else base_hz)
    except AssertionError as e:
        issues.append(f"CLKDIV={divider} nominal XTAL: {e}")
    assert c.xram[0x7272]==divider and not clock.armed(c)
    c.write(0x89,0xa5)
    c.write(0x8e,0xf2)
    out=p.line(b"CLOCK 1\r")
    assert b'ERROR' not in out,out
    assert c.read(0x89)==0xa0 and c.read(0x8e)==0x72
    assert (0xfea0,0) in c.xfr_writes
    assert (c.read(0x8c)<<8|c.read(0x8a))==reload
    clock.waiting(c)
    assert clock.armed(c) and c.xram[clock.ENABLED] and clock.current(c)==(0,0)
    if extended:
        for checkpoint in (5,10):
            for i in range(1000):
                assert clock.deliver(c,detailed=i in (0,199,999))
            assert clock.current(c)==(0,checkpoint)
            clock.console_value(p,"TIME",checkpoint)
            clock.waiting(c)
        for _ in range(199): assert clock.deliver(c)
        def foreground(cpu):
            del cpu.steps[spec.get]
            assert not cpu.read(0xaf)&0x80 and clock.armed(cpu)
            assert clock.deliver(cpu,detailed=True)
        c.steps[spec.get]=foreground
        clock.console_value(p,"TIME",11)
        assert clock.current(c)==(0,11) and spec.get not in c.steps
        for _ in range(37): assert clock.deliver(c)
        assert clock.current(c)==(37,11)
        out=p.line(b"TIME=257\r")
        assert b"ERROR" not in out and clock.current(c)==(0,257),(out,clock.current(c))
        clock.console_value(p,"TIME",257)
    else:
        for _ in range(1000): assert clock.deliver(c)
        clock.console_value(p,"TIME",5)
    out=p.line(b"CLOCK 0\r")
    assert b"ERROR" not in out and not clock.armed(c) and not c.xram[clock.ENABLED],out
    assert not any(clock.deliver(c) for _ in range(1000))
    clock.console_value(p,"TIME",257 if extended else 5)
    print(f"PASS CLKDIV={divider} TH0/TL0 {reload:04X}; IRQ during SDK GET; CLOCK 0 freeze")
    if extended:
        clock.console_value(p,"2+3",5)
        clock.console_value(p,"123+456",579)
        for command in (b"10 FOR I=1 TO 3\r",b"20 PRINT I\r",b"30 NEXT I\r"):
            out=p.line(command)
            assert b"ERROR" not in out,(command,out)
        out=p.line(b"LIST\r")
        assert re.search(rb"(?is)10\s+FOR.+20\s+PRINT.+30\s+NEXT",out),out
        out=p.line(b"RUN\r")
        assert re.search(rb"(?s)[ \t]1[ \t\r\n].*[ \t]2[ \t\r\n].*[ \t]3[ \t\r\n]",out),out
        out=p.line(b"20 PRINT I*10\r")
        assert b"ERROR" not in out,out
        out=p.line(b"RUN\r")
        assert re.search(rb"(?s)[ \t]10[ \t\r\n].*[ \t]20[ \t\r\n].*[ \t]30[ \t\r\n]",out),out
        p.line(b"NEW\r")
        out=p.line(b"LIST\r")
        assert b"FOR" not in out and b"NEXT" not in out,out
        print("PASS PRINT/arithmetic, FOR/NEXT, RUN/LIST, line replacement, and NEW")

def check(version,path=None,expected=None,start_override=None):
    spec=VERSIONS[version]
    if start_override is not None:
        spec=Version(spec.image,start_override,spec.get,spec.irq,spec.banner,spec.historic_xtal)
    path=path or PORTS/spec.image
    raw=path.read_bytes()
    sha=sha256(raw).hexdigest()
    print(f"V{version} {path.name} SHA-256 {sha}")
    if expected: assert sha==expected,(sha,expected)
    mem=load_ihex(raw)
    assert at(mem,0xcb,3)==USB_ISR
    assert at(mem,0x0b,3)==bytes((2,spec.irq>>8,spec.irq&255))
    clock.IRQ_TARGET=spec.irq # only this Python process's actual IRQ destination comparator
    verify_irq_preserves(mem,spec)
    issues=[]
    replay(mem,spec,0,40_000_000,0xbee5,True,issues)
    replay(mem,spec,2,20_000_000,0xdf73,False,issues)
    if issues:
        for problem in issues: print("FAIL "+problem)
        raise AssertionError("cold-start/XTAL regressions; clock behavior alone is not acceptance")
    print(f"PASS V{version} actual HEX software coverage; no board operation")

def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('version',choices=tuple(VERSIONS)+('all',))
    args.add_argument('--image',type=Path,help='non-default HEX, e.g. a candidate in a new build directory')
    args.add_argument('--sha',help='expected exact Intel HEX SHA-256')
    args.add_argument('--start',type=lambda s:int(s,0),help='override start after hardware USB bootstrap')
    a=args.parse_args()
    if a.version!='all':
        check(a.version,a.image,a.sha,a.start)
    else:
        if any((a.image,a.sha,a.start)): args.error("overrides require one version")
        failures=[]
        for version in VERSIONS:
            try: check(version)
            except (AssertionError,FileNotFoundError) as e:
                failures.append((version,str(e)))
        if failures: raise SystemExit(f"FAIL: {failures!r}")

if __name__=='__main__':
    main()
