#!/usr/bin/env python3
"""Instruction-level regression for the native Ai8051U USB-safe Timer0 clock.

Only executes candidate HEX bytes in the same deterministic 8051 instruction model
as test_candidate.py. No serial or USB devices, flashing, or measured clock timing.
Manual timer delivery models hardware accepting an enabled IRQ and clearing TF0.
"""
from __future__ import annotations
import argparse
from hashlib import sha256
from pathlib import Path
import re

from audit import HERE, at, load_ihex
from test_candidate import MCS51, Pipe

FRAC, SECL, SECH, ENABLED = range(0x7274,0x7278)
C_GET=0x8314
IRQ_VECTOR=0x000b
IRQ_TARGET=0x3c00
EA, ET0, TR0, TF0=0xaf,0xa9,0x8c,0x8d

def current(c):
    return c.xram[FRAC], c.xram[SECL] | (c.xram[SECH]<<8)

def armed(c):
    return all(c.bit(b) for b in (EA,ET0,TR0))

def set_clock(c, seconds, fraction):
    c.xram[FRAC:SECH+1]=bytes((fraction,seconds&255,seconds>>8))

def deliver(c, detailed=False):
    """Deliver one explicitly scheduled overflow if the machine would allow it."""
    if not armed(c):
        return False
    p, sp=c.pc,c.read(0x81)
    if detailed:
        old_sfr=bytes(c.sfr)
        old_live=bytes(c.iram[:sp+1])
        old_xram=bytes(c.xram)
    c.putbit(TF0,True)
    c.putbit(TF0,False) # Timer0 request is cleared by the MCS-51 interrupt entry.
    c.call(IRQ_VECTOR) # Core stacks interrupted PC, just like this two-byte call.
    seq=[]
    while c.pc!=p:
        assert len(seq)<140,f"Timer0 ISR did not return: {seq[-12:]}"
        seq.append(c.pc)
        c.step()
    assert IRQ_TARGET in seq and c.code[seq[-1]]==0x32,("wrong IRQ or no RETI",seq)
    assert c.read(0x81)==sp,("IRQ changed SP",sp,c.read(0x81))
    if detailed:
        assert bytes(c.iram[:sp+1])==old_live, "Timer0 corrupted live IRAM"
        # Legacy timers/EA may expose flag changes; all non-timer state must round-trip.
        allowed_sfr={0x88,0x8a,0x8c}
        corrupt_sfr=[f"{i:02X}" for i,(a,b) in enumerate(zip(old_sfr,c.sfr))
                     if a!=b and i not in allowed_sfr]
        assert not corrupt_sfr,("Timer0 trashed CPU/interrupt/DPTR state",corrupt_sfr)
        assert c.xram[:FRAC]==old_xram[:FRAC] and c.xram[ENABLED:]==old_xram[ENABLED:],"Timer0 corrupted other XRAM"
    return True

def console_value(pipe, variable, expected):
    v=pipe.line(f"PRINT {variable}\r".encode())
    print(f"PRINT {variable} -> {v!r}")
    pattern=rb"(?m)(?:\r\n)[ \t]*"+re.escape(str(expected).encode())+rb"[ \t]*(?:\r|\n)"
    assert re.search(pattern,v),(expected,v)

def waiting(c):
    assert c.pc==C_GET and c.read(0xaf)&0x80 and c.read(0x81)>=0x82, (
        "not suspended in SDK GET",hex(c.pc),hex(c.read(0xaf)),hex(c.read(0x81)))


class ClockCPU(MCS51):
    """Two Ai8051U XFRs needed to check real XFR writes; timer events remain explicit."""
    def __init__(self, mem, divider):
        super().__init__(mem,0x3b00)
        self.extended={0xfe01:divider,0xfea0:0xa5}
        self.xfr_writes=[]
    def xread(self, addr):
        if self.read(0xba)&0x80 and addr in self.extended:
            return self.extended[addr]
        return super().xread(addr)
    def xwrite(self, addr,value):
        if self.read(0xba)&0x80 and addr in self.extended:
            self.extended[addr]=value&255
            self.xfr_writes.append((addr,value&255))
        else:
            super().xwrite(addr,value)

def clock_configuration(mem):
    for divider, reload, hz in ((0,0xbee5,40_000_000),(2,0xdf73,20_000_000)):
        c=ClockCPU(mem,divider)
        p=Pipe(c,(0x833c,C_GET,0x82ec))
        p.wait_for_input()
        assert c.xram[0x7272]==divider,("CLKDIV was not captured at boot",divider)
        # This tests bitwise preservation of unrelated SFR state while selecting mode 0 and 12T.
        c.write(0x89,0xa5)
        c.write(0x8e,0xf2)
        p.line(b"CLOCK 1\r")
        assert c.read(0x89)==0xa0 and c.read(0x8e)==0x72,("Timer0 mode or 12T setup wrong",divider)
        assert (0xfea0,0) in c.xfr_writes,("TM0PS XFR not reset",divider)
        assert c.read(0x8c)<<8|c.read(0x8a)==reload,(divider,hex(c.read(0x8c)<<8|c.read(0x8a)))
        assert armed(c)
        console_value(p,"XTAL",hz)
        print(f"PASS CLKDIV={divider}: frequency {hz:,} Hz, auto-reload {reload:04X}, Timer0 12T/mode0, TM0PS=0")

def transport_irq_gate(mem):
    for active in (False,True):
        for entry,hook in ((0x3800,0x833c),(0x3900,C_GET),(0x3a00,0x82ec)):
            c=MCS51(mem,0x27e0)
            c.write(0xa8,0x82 if active else 0x00)
            c.write(0x88,0x10 if active else 0x00)
            c.write(0x81,0x6c)
            c.xram[ENABLED]=int(active)
            c.xram[0x7271]=0x91
            c.iram[:]=bytes((91*i+37*entry+int(active))&255 for i in range(256))
            expected=bytes(c.iram[:0x6d])
            def sdk(cpu):
                assert cpu.read(0xa8)==(0x82 if active else 0x80)
                assert cpu.read(0xaf)&0x80
                assert deliver(cpu,detailed=True)==active
                cpu.xram[0x72fc]=0
                cpu.ret()
            c.hooks[hook]=sdk
            c.call(entry)
            c.until(lambda cpu:cpu.pc==0x27e0,12_000)
            assert c.hits=={hook:1},c.hits
            assert bytes(c.iram[:0x6d])==expected
            assert c.read(0xa8)==(0x82 if active else 0)
            assert not c.read(0xaf)&0x80
            assert current(c)==(int(active),0)
    print("PASS GET, PUT and READY each enable only ET0 plus EA when CLOCK is on, and preserve BASIC IRAM")

def console_wallclock(mem):
    c=MCS51(mem,0x3b00)
    p=Pipe(c,(0x833c,C_GET,0x82ec))
    p.wait_for_input()
    print("cold start:",repr(bytes(p.t)))
    assert b"BASIC V1.4.beta4/RD2" in p.t
    waiting(c)
    assert not armed(c) and c.xram[ENABLED]==0

    out=p.line(b"CLOCK 1\r")
    assert b"ERROR" not in out,out
    waiting(c)
    assert armed(c) and c.xram[ENABLED]!=0,("CLOCK 1 failed to keep Timer0 active during blocking SDK GET",
                                         hex(c.read(0xa8)),hex(c.read(0x88)),c.xram[ENABLED])
    assert current(c)==(0,0),current(c)
    for expected in (5,10):
        for i in range(1000):
            assert deliver(c,detailed=i in (0,199,999))
        assert current(c)==(0,expected),current(c)
        console_value(p,"TIME",expected)
        waiting(c)
    print("PASS 1,000/2,000 Timer0 IRQs in actual blocking USB GET context -> TIME 5/10")

    for i in range(199): assert deliver(c)
    assert current(c)==(199,10),current(c)
    def foreground(cpu):
        del cpu.steps[0x3900]
        assert not cpu.read(0xaf)&128,"not in guest BASIC IRQ ownership"
        assert armed(cpu) and deliver(cpu,detailed=True)
        assert current(cpu)==(0,11),current(cpu)
    # This hook stops *before* the actual GET entry, so all guest state still lives in IRAM.
    c.steps[0x3900]=foreground
    console_value(p,"TIME",11)
    assert 0x3900 not in c.steps,"did not exercise Timer0 while BASIC owns IRAM"
    print("PASS one continuous 200-tick second across 199 SDK + one BASIC IRQ")

    for _ in range(37): assert deliver(c)
    assert current(c)==(37,11)
    reply=p.line(b"TIME=257\r")
    assert b"ERROR" not in reply,reply
    assert current(c)==(0,257),current(c)
    console_value(p,"TIME",257)
    print("PASS TIME assignment replaces shared seconds and resets fractional ticks")

    out=p.line(b"CLOCK 0\r")
    assert b"ERROR" not in out,out
    waiting(c)
    assert not c.bit(ET0) and not c.bit(TR0) and c.xram[ENABLED]==0
    unchanged=current(c)
    for i in range(1000): assert not deliver(c)
    assert current(c)==unchanged==(0,257)
    console_value(p,"TIME",257)
    print("PASS CLOCK 0 freezes TIME through 1,000 offered overflows then resumes console")

def irq_abi(mem,reload=None):
    assert at(mem,IRQ_VECTOR,3)==b'\x02\x3c\x00',"wrong native Timer0 ISR vector"
    # Ordinary increments, 199->0 rollover, carry across seconds bytes, and
    # 16-bit rollover. Vary guest/SDK and the caller's register bank, DPTR, and upper IRAM.
    seeds=((0,0),(1,98),(6,199),(0xff,199),(0xffff,199))
    count=0
    for bank in range(4):
        for sdk in (False,True):
            for seconds,frac in seeds:
                c=MCS51(mem,C_GET if sdk else 0x27e0)
                c.iram[:]=bytes((131*i+17*bank+frac)&255 for i in range(256))
                c.xram[:]=bytes((73*i+19*bank+frac)&255 for i in range(0x8000))
                c.write(0x81,0x95 if sdk else 0x62)
                c.write(0xa8,0x82)
                c.write(0x88,0x10)
                c.write(0xaf,0x91 if sdk else 0x04)
                c.write(0xba,0xa2 if sdk else 0x22)
                c.write(0xd0,0xc4|(bank<<3))
                c.write(0xe0,0x91+bank)
                c.write(0xf0,0xc6-bank)
                c.write(0xe3,0)
                c.parity()
                c.dptr=0xeda1+bank
                c.xram[ENABLED]=1
                set_clock(c,seconds,frac)
                assert deliver(c,detailed=True)
                want=((frac+1)%200,(seconds+(frac==199))&65535)
                assert current(c)==want,(sdk,bank,seconds,frac,current(c),want)
                if reload is not None:
                    got=c.read(0x8c)<<8|c.read(0x8a)
                    assert got==reload,(f"expected reload {reload:04X}",hex(got))
                count+=1
    print(f"PASS {count} real ISR vectors: carry, time rollover, stack, CPU, both IRAM owners, retained XRAM")

def pre_fix(mem):
    c=MCS51(mem,0x3b00)
    p=Pipe(c,(0x833c,C_GET,0x82ec))
    p.wait_for_input()
    p.line(b"CLOCK 1\r")
    waiting(c)
    assert not armed(c) and c.bit(TR0) and not c.bit(ET0)
    assert not any(deliver(c) for _ in range(1000))
    console_value(p,"TIME",0)
    print("EXPECTED NEGATIVE CONTROL: original image freezes while USB GET owns IRAM")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('image',type=Path,nargs='?',
                    default=HERE/'out-clock/Ai8051U-BASIC52-v1.4beta4-USB-clock.hex')
    ap.add_argument('--pre-fix',action='store_true',help='prove old image fails to count in blocked GET')
    ap.add_argument('--reload',type=lambda s:int(s,0),help='expected TH0:TL0 after actual ISR')
    a=ap.parse_args()
    if a.pre_fix and a.image==ap.get_default('image'):
        a.image=HERE/'out/Ai8051U-BASIC52-v1.4beta4-USB.hex'
    raw=a.image.read_bytes()
    print(f"{a.image.name} SHA-256 {sha256(raw).hexdigest()}")
    mem=load_ihex(raw)
    if a.pre_fix:
        pre_fix(mem)
    else:
        irq_abi(mem,a.reload)
        transport_irq_gate(mem)
        clock_configuration(mem)
        console_wallclock(mem)
if __name__=='__main__':
    main()
