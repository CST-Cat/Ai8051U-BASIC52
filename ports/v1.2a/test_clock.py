#!/usr/bin/env python3
"""V1.2a old/new native-clock regression. Runs instructions only; no board/USB devices."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
sys.path.insert(0,str(HERE.parent/"v1.4"))
from audit import load_ihex
from test_candidate import MCS51,Pipe
from test_wall_clock import (armed,C_GET,clock_configuration,console_value,deliver,current,
  ClockCPU,EA,ET0,TR0,irq_abi,transport_irq_gate,waiting)

STEM="Ai8051U-BASIC52-v1.2a-USB-clock"
BASE=ROOT/"build/basic_final.hex"
NEW=HERE/"out-clock"/(STEM+".hex")
BASE_SHA="2d1767c8739bfa5cd7b0d88f6aac71858e3ce24ae01cbed5d110b218c95b0d74"
NEW_SHA="2c0e8e950f35ce7b95b34c98d5bcbb6cdf5f4af523b194bc88330f5ce11af577"

def read(p,want):
    v=p.read_bytes()
    assert sha256(v).hexdigest()==want,p
    return load_ihex(v)

def boot(mem,entry):
    c=MCS51(mem,entry)
    p=Pipe(c,(0x833c,C_GET,0x82ec))
    p.wait_for_input()
    print(repr(bytes(p.t)),flush=True)
    assert b"*MCS-51(tm) BASIC V1.2a*" in p.t and b"READY" in p.t and p.t.endswith(b">")
    return c,p

def old(mem):
    c,p=boot(mem,0x3000)
    p.line(b"TIME=0\r")
    assert b"ERROR" not in p.line(b"CLOCK 1\r")
    waiting(c)
    assert c.bit(TR0) and c.bit(EA) and not c.bit(ET0)
    assert not any(deliver(c) for _ in range(2000))
    console_value(p,"TIME",0)
    print("PASS old image negative control: same SDK owner, ET0 masked",flush=True)

def clock_reload(mem,native_xtal=False):
    for divider,reload in ((0,0xbee5),(2,0xdf73)):
        c=ClockCPU(mem,divider)
        p=Pipe(c,(0x833c,C_GET,0x82ec))
        p.wait_for_input()
        assert b"BASIC V1.2a" in p.t and b"BAD ARGUMENT" not in p.t,bytes(p.t)
        c.write(0x89,0xa5)
        c.write(0x8e,0xf2)
        p.line(b"CLOCK 1\r")
        assert c.read(0x89)==0xa0 and c.read(0x8e)==0x72
        assert (0xfea0,0) in c.xfr_writes and (c.read(0x8c)<<8|c.read(0x8a))==reload
        assert armed(c)
        console_value(p,"XTAL", (40_000_000 if divider!=2 else 20_000_000) if native_xtal else 11059200)
        print(f"PASS actual Timer0 reload {reload:04X} at SDK CLKDIV={divider}; reported XTAL validated",flush=True)

def new(mem,native_xtal=False):
    irq_abi(mem)
    transport_irq_gate(mem)
    clock_reload(mem,native_xtal)
    c,p=boot(mem,0x3b00)
    p.line(b"TIME=0\r")
    assert b"ERROR" not in p.line(b"CLOCK 1\r")
    for expect in (5,10):
        waiting(c);assert armed(c)
        for n in range(1000):assert deliver(c,detailed=n in (0,199,999))
        assert current(c)==(0,expect)
        console_value(p,"TIME",expect)
    for _ in range(37): assert deliver(c)
    assert current(c)==(37,10)
    assert b"ERROR" not in p.line(b"TIME=257\r")
    assert current(c)==(0,257)
    console_value(p,"TIME",257)
    assert b"ERROR" not in p.line(b"CLOCK 0\r")
    for _ in range(1000): assert not deliver(c)
    assert current(c)==(0,257)
    console_value(p,"TIME",257)
    print("PASS corrected image: TIME=5/10 in blocked GET; atomic assignment; CLOCK 0 freeze",flush=True)
    for text,expected in (
        (b'PRINT 2+3\r',rb'\r\n 5 \r\n'),
        (b'PRINT SIN(PI/2)\r',rb'\r\n 1 \r\n'),
        (b'XBY(8192)=65\r',rb'>'),
        (b'PRINT XBY(8192)\r',rb'\r\n 65 \r\n'),
        (b'XBY(29556)=99\r',rb'XRAM ADDRESS OUT OF RANGE'),
        (b'MTOP=29536\r',rb'XRAM ADDRESS OUT OF RANGE'),
        (b'10 FOR I=1 TO 3\r',rb'>'),
        (b'20 PRINT I\r',rb'>'),
        (b'30 NEXT I\r',rb'>'),
        (b'LIST\r',rb'FOR I=1 TO 3.*20 .*PRINT I.*30 .*NEXT I'),
        (b'RUN\r',rb'\r\n 1 \r\n 2 \r\n 3 \r\n'),
        (b'NEW\r',rb'>'),
    ):
        reply=p.line(text)
        assert re.search(expected,reply,re.S),(text,reply)
        print("PASS",repr(text),flush=True)

if __name__=="__main__":
    par=argparse.ArgumentParser(description=__doc__)
    par.add_argument("--native-xtal",action="store_true")
    args=par.parse_args()
    old(read(BASE,BASE_SHA))
    if args.native_xtal:
        path=HERE/"out-clock-native-xtal"/(STEM+"-native-xtal.hex")
        new(read(path,"db43baf1118bb7742d83ebd376929ddd38d8c4dfee67f88c0caa61e28697545e"),native_xtal=True)
    else:
        new(read(NEW,NEW_SHA))
