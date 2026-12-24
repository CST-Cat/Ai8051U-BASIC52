#!/usr/bin/env python3
"""Instruction-level tests for actual BASIC-52 HEX, with USB peripheral calls stubbed.

No MCU access, flashing, OS VM, USB timing or Ai8051U-specific peripheral simulation.
Run with Windows Python from any directory; no external Python packages.
"""
from __future__ import annotations
import argparse
from collections import deque
from hashlib import sha256
from pathlib import Path
import random
import re

from audit import HERE, ROOT, PINNED, LENS, at, edge, load_ihex

class MCS51:
    """8051 instruction subset covering BASIC; assert on any unsupported opcode."""
    def __init__(self, code, pc=0, xram_limit=0x8000, rd2=False):
        self.code = bytearray([255])*0x10000
        for a,b in code.items():
            self.code[a]=b
        self.pc, self.count = pc, 0
        self.iram = bytearray(256)
        self.sfr = bytearray(256)
        self.sfr[0x81] = 7
        for a in (0x80,0x90,0xa0,0xb0):
            self.sfr[a] = 255
        self.xram = bytearray(xram_limit)
        self.rd2=rd2
        self.secondary=bytearray(2)
        self.hooks = {}
        self.hits = {}
        self.steps = {}

    @property
    def dptr(self):
        return self.read(0x82) | self.read(0x83)<<8
    @dptr.setter
    def dptr(self,v):
        self.write(0x82,v)
        self.write(0x83,v>>8)
    def rreg(self,n):
        return (self.sfr[0xd0]&0x18)+n
    def read(self,d):
        if d<0x80:
            return self.iram[d]
        if self.rd2 and d in (0x82,0x83) and self.sfr[0xa2]&1:
            return self.secondary[d-0x82]
        return self.sfr[d]
    def write(self,d,v):
        v &= 255
        if d<0x80:
            self.iram[d]=v
        elif self.rd2 and d in (0x82,0x83) and self.sfr[0xa2]&1:
            self.secondary[d-0x82]=v
        else:
            self.sfr[d]=v
    def bit(self, n):
        return bool(self.read(n&0xf8 if n&0x80 else 0x20+(n>>3)) & (1<<(n&7)))
    def putbit(self,n,v):
        a=n&0xf8 if n&0x80 else 0x20+(n>>3)
        mask=1<<(n&7)
        self.write(a, (self.read(a)&~mask)|(mask if v else 0))
    def xread(self,a):
        return self.xram[a] if a<len(self.xram) else 255
    def xwrite(self,a,v):
        if a<len(self.xram):
            self.xram[a]=v&255
    def push(self,b):
        self.sfr[0x81]=(self.sfr[0x81]+1)&255
        self.iram[self.sfr[0x81]]=b&255
    def pop(self):
        n=self.sfr[0x81]
        self.sfr[0x81]=(n-1)&255
        return self.iram[n]
    def call(self, target):
        self.push(self.pc)
        self.push(self.pc>>8)
        self.pc=target
    def ret(self):
        hi=self.pop()
        self.pc=(hi<<8)|self.pop()
    def parity(self):
        self.sfr[0xd0]=(self.sfr[0xd0]&254)|(self.sfr[0xe0].bit_count()&1)
    def step(self):
        self.count+=1
        p=self.pc
        if p in self.steps:
            self.steps[p](self)
        if p in self.hooks:
            self.hits[p]=self.hits.get(p,0)+1
            self.hooks[p](self)
            self.parity()
            return
        op=self.code[p]
        n=LENS[op]
        q=(p+n)&65535
        b=self.code[(p+1)&65535]
        d=self.code[(p+2)&65535]
        rel=q+((b if n==2 else d)^128)-128
        a=self.sfr[0xe0]
        cy=bool(self.sfr[0xd0]&128)
        mode=op&15
        rg=self.rreg(op&7)
        indirect=self.iram[self.rreg(op&1)]
        self.pc=q
        if op==0: pass
        elif op&31==1: self.pc=(q&0xf800)|((op&0xe0)<<3)|b
        elif op&31==17: self.call((q&0xf800)|((op&0xe0)<<3)|b)
        elif op==0x02: self.pc=(b<<8)|d
        elif op==0x12: self.call((b<<8)|d)
        elif op in (0x22,0x32): self.ret()
        elif op in (0x03,0x13,0x23,0x33):
            if op&0x20: self.sfr[0xe0]=((a<<1)&255)|(int(cy) if op&0x10 else a>>7)
            else: self.sfr[0xe0]=(a>>1)|((int(cy) if op&0x10 else a&1)<<7)
            if op&0x10: self.putbit(0xd7, a&128 if op&0x20 else a&1)
        elif 0x04<=op<=0x0f or 0x14<=op<=0x1f:
            delta=-1 if op&16 else 1
            if mode==4: self.sfr[0xe0]=(a+delta)&255
            elif mode==5: self.write(b,self.read(b)+delta)
            else:
                i=indirect if mode<=7 else rg
                self.iram[i]=(self.iram[i]+delta)&255
        elif op in (0x10,0x20,0x30):
            yes=self.bit(b)
            if yes==(op!=0x30):
                self.pc=rel
                if op==0x10: self.putbit(b,False)
        elif 0x24<=op<=0x2f or 0x34<=op<=0x3f or 0x94<=op<=0x9f:
            v=b if mode==4 else self.read(b) if mode==5 else self.iram[indirect if mode<8 else rg]
            c=int(cy) if op>=0x30 else 0
            sub=op>=0x90
            t=a-v-c if sub else a+v+c
            carry=t<0 if sub else t>255
            aux=(a&15)<(v&15)+c if sub else (a&15)+(v&15)+c>15
            ov=((a^v)&(a^t)&128) if sub else (~(a^v)&(a^t)&128)
            self.putbit(0xd7,carry)
            self.putbit(0xd6,aux)
            self.putbit(0xd2,ov)
            self.sfr[0xe0]=t&255
        elif op in (0x40,0x50,0x60,0x70,0x80):
            if {0x40:cy,0x50:not cy,0x60:a==0,0x70:a!=0,0x80:True}[op]:
                self.pc=rel
        elif op>>4 in (4,5,6) and mode>=2:
            fn=(int.__or__,int.__and__,int.__xor__)[(op>>4)-4]
            if mode<=3: self.write(b,fn(self.read(b),a if mode==2 else d))
            else:
                v=b if mode==4 else self.read(b) if mode==5 else self.iram[indirect if mode<8 else rg]
                self.sfr[0xe0]=fn(a,v)
        elif op in (0x72,0x82,0xa0,0xb0):
            v=self.bit(b) != (op in (0xa0,0xb0))
            self.putbit(0xd7, (cy and v) if op in (0x82,0xb0) else (cy or v))
        elif op==0x73: self.pc=self.dptr+a
        elif op==0x74: self.sfr[0xe0]=b
        elif op==0x75: self.write(b,d)
        elif 0x76<=op<=0x7f: self.iram[indirect if mode<8 else rg]=b
        elif op==0x83: self.sfr[0xe0]=self.code[(q+a)&65535]
        elif op==0x93: self.sfr[0xe0]=self.code[(self.dptr+a)&65535]
        elif op==0x84:
            divisor=self.sfr[0xf0]
            self.putbit(0xd7,False)
            self.putbit(0xd2,not divisor)
            if divisor: self.sfr[0xe0],self.sfr[0xf0]=divmod(a,divisor)
        elif op==0xa4:
            v=a*self.sfr[0xf0]
            self.putbit(0xd7,False)
            self.putbit(0xd2,v>255)
            self.sfr[0xe0],self.sfr[0xf0]=v&255,v>>8
        elif op==0x85: self.write(d,self.read(b))
        elif 0x86<=op<=0x8f: self.write(b,self.iram[indirect if mode<8 else rg])
        elif op==0x90: self.dptr=(b<<8)|d
        elif op==0x92: self.putbit(b,cy)
        elif op==0xa2: self.putbit(0xd7,self.bit(b))
        elif op==0xa3: self.dptr=self.dptr+1
        elif 0xa6<=op<=0xaf: self.iram[indirect if mode<8 else rg]=self.read(b)
        elif op in (0xb2,0xc2,0xd2): self.putbit(b,not self.bit(b) if op==0xb2 else op==0xd2)
        elif op in (0xb3,0xc3,0xd3): self.putbit(0xd7,not cy if op==0xb3 else op==0xd3)
        elif 0xb4<=op<=0xbf:
            left=a if mode<=5 else self.iram[indirect if mode<8 else rg]
            right=self.read(b) if mode==5 else b
            self.putbit(0xd7,left<right)
            if left!=right: self.pc=rel
        elif op==0xc0: self.push(self.read(b))
        elif op==0xd0: self.write(b,self.pop())
        elif op==0xc4: self.sfr[0xe0]=((a<<4)|(a>>4))&255
        elif 0xc5<=op<=0xcf:
            if op==0xc5:
                self.sfr[0xe0]=self.read(b)
                self.write(b,a)
            else:
                i=indirect if mode<8 else rg
                self.sfr[0xe0],self.iram[i]=self.iram[i],a
        elif op in (0xd6,0xd7):
            v=self.iram[indirect]
            self.sfr[0xe0]=(a&240)|(v&15)
            self.iram[indirect]=(v&240)|(a&15)
        elif op==0xd4:
            t=a+(6 if a&15>9 or self.bit(0xd6) else 0)
            adjust=cy or t>0x9f
            t+=0x60 if adjust else 0
            self.sfr[0xe0]=t&255
            self.putbit(0xd7,adjust or t>255)
        elif op==0xd5 or 0xd8<=op<=0xdf:
            v=((self.read(b) if op==0xd5 else self.iram[rg])-1)&255
            if op==0xd5: self.write(b,v)
            else: self.iram[rg]=v
            if v: self.pc=rel
        elif op in (0xe0,0xe2,0xe3,0xf0,0xf2,0xf3):
            addr=self.dptr if mode==0 else (self.sfr[0xa0]<<8)|indirect
            if op&16: self.xwrite(addr,a)
            else: self.sfr[0xe0]=self.xread(addr)
        elif op==0xe4: self.sfr[0xe0]=0
        elif op==0xf4: self.sfr[0xe0]=a^255
        elif op==0xe5: self.sfr[0xe0]=self.read(b)
        elif op==0xf5: self.write(b,a)
        elif 0xe6<=op<=0xef: self.sfr[0xe0]=self.iram[indirect if mode<8 else rg]
        elif 0xf6<=op<=0xff: self.iram[indirect if mode<8 else rg]=a
        else: raise AssertionError(f"unsupported opcode {op:02X} at {p:04X}")
        self.pc&=65535
        self.parity()

    def until(self, pred, limit=3_000_000):
        from collections import deque
        hist=deque(maxlen=24)
        for _ in range(limit):
            if pred(self): return
            hist.append(self.pc)
            self.step()
        raise AssertionError("instruction budget exhausted: "+" ".join(f"{p:04X}" for p in hist))

class Pipe:
    """Intercept C transport, not interpreter ABI or context-switch assembly."""
    def __init__(self, cpu, addresses, native=True):
        self.cpu=cpu
        self.q=deque()
        self.t=bytearray()
        self.ready=[]
        self.wait=False
        self.native=native
        self.addresses=addresses
        cpu.hooks.update(zip(addresses,(self.tx,self.rx,self.status)))
    def _bridge_state(self,cpu,seed):
        assert cpu.bit(0xaf) and cpu.read(0xaf)&0x80, "USB C hook entered without IRQ enabled"
        assert cpu.read(0x81)>=0x82, "USB C hook did not switch to upper stack"
        for i in range(8,0x30): cpu.iram[i]=(seed+i)&255
        for i in range(8): cpu.iram[i]=(seed+0x90+i)&255
        cpu.dptr=0x7ade^seed
        cpu.write(0xe0,seed+42)
        cpu.write(0xf0,seed+63)
        cpu.write(0xd0,0xc4)
    def tx(self,cpu):
        self.t.append(cpu.xram[0x72fc] if self.native else cpu.iram[cpu.rreg(5)])
        if self.native: self._bridge_state(cpu,0x42)
        cpu.ret()
    def rx(self,cpu):
        if not self.q:
            self.wait=True
            return
        b=self.q.popleft()
        if self.native:
            self._bridge_state(cpu,0x81)
            cpu.xram[0x72fc]=b
        else:
            cpu.write(0xe0,b&127)
        cpu.ret()
    def status(self,cpu):
        ready=bool(self.q)
        self.ready.append(ready)
        if self.native:
            self._bridge_state(cpu,0xc7)
            cpu.xram[0x72fc]=int(ready)
        else:
            cpu.putbit(0xd7,ready)
        cpu.ret()
    def wait_for_input(self):
        self.wait=False
        self.cpu.until(lambda cpu:self.wait)
    def line(self,data):
        i=len(self.t)
        self.q.extend(data)
        self.wait_for_input()
        assert not self.q, f"input not consumed: {data!r}: {bytes(self.q)!r}"
        return bytes(self.t[i:])

def dptr_swap(mem, addr):
    rng=random.Random(0xa18051)
    examples=[(0,0),(0xffff,0),(0x7360,0x7361),(0xffff,0xffff),(0xff,0x8000),(0x00cb,0x1234)]
    examples+=[(rng.randrange(65536),rng.randrange(65536)) for _ in range(256)]
    for bank in range(4):
        for old0,old1 in examples:
            c=MCS51(mem,0x27e0)
            c.iram[:]=rng.randbytes(256)
            c.xram[0x735f:0x7363]=bytes((0x95,old1&255,old1>>8,0xca))
            c.dptr=old0
            c.write(0xa8, rng.randrange(128))
            c.write(0xaf, rng.randrange(128))
            c.write(0xe3, 0)
            c.write(0xe0, rng.randrange(256))
            c.write(0xf0, rng.randrange(256))
            c.write(0xd0, (rng.randrange(256)&0xe6)|(bank<<3))
            c.parity()
            c.write(0x81,0x50)
            before_regs=bytes(c.iram[:0x51])
            before_sfr=bytes(c.sfr)
            for one,two in ((old1,old0),(old0,old1)):
                c.call(addr)
                c.until(lambda cpu:cpu.pc==0x27e0,150)
                assert c.dptr==one and int.from_bytes(c.xram[0x7360:0x7362],'little')==two,(bank,old0,old1,c.dptr)
                assert c.xram[0x735f]==0x95 and c.xram[0x7362]==0xca,"shadow write outside bounds"
                assert c.iram[:0x51]==before_regs,(bank,"active IRAM clobbered")
                expected=bytearray(before_sfr)
                expected[0x82:0x84]=one.to_bytes(2,'little')
                assert c.sfr==expected,(bank,"SFR clobbered")
    print(f"PASS DPTR exchange: {len(examples)*4*2} actual helper calls across all 4 register banks")

def switch_sites(mem,orig):
    patched=0; blocked=0; checked=0
    for a in range(0xffff):
        if at(orig,a,2)!=b'\x05\xa2': continue
        now=at(mem,a,2)
        assert now!=b'\x05\xa2',f"unported native DPS at {a:04X}"
        if now[0]&31==17:
            _,dst,_,_=edge(mem,a)
            assert at(mem,dst,3)==b'\x02\x34\x00',f"bad ACALL trampoline {a:04X}->{dst:04X}"
            patched+=1
        elif (a,now,at(mem,a,3)) in ((0x0a25,b'\x02\x36',b'\x02\x36\x30'),
                                   (0x1803,b'\x02\x36',b'\x02\x36\x60')):
            checked+=1
        else:
            assert (0x09bc<=a<=0x09f3 or 0x1142<=a<=0x114d or 0x1844<=a<=0x1862 or
                    0x6683<=a<=0x66a2 or 0x6a5b<=a<=0x6a8c), f"unexplained former DPS at {a:04X}"
            blocked+=1
    assert (patched,checked,blocked) in ((44,0,5),(42,2,5)),(patched,checked,blocked)
    print(f"PASS all {patched} ACALL vectors, {checked} checked swap gates, and {blocked} displaced legacy DPS sites")


def bridge_contract(mem):
    """Run START and native USB wrappers with synthetic but clobbering C endpoints."""
    s=MCS51(mem,0x3b00)
    s.xram[0x7360:0x7362]=b'\x77\x99'
    s.iram[:]=bytes((i*93+17)&255 for i in range(256))
    s.write(0xaf,0xb5)
    s.write(0xa8,0x80)
    s.write(0xba,0xa2)
    boot_ram=bytes(s.iram)
    s.until(lambda c:c.pc==0x0391,9000)
    assert not s.bit(0xaf) and not s.read(0xaf)&0x80,"boot did not mask IRQ"
    assert s.xram[0x7360:0x7362]==bytes(2),"boot did not clear logical DPTR shadow"
    assert s.xram[0x7000:0x7100]==boot_ram,"boot failed to snapshot full 256-byte SDK IRAM"
    assert s.xram[0x7271]==0xa2 and s.read(0xba)==0x22,"boot P_SW2 crossing wrong"

    assert at(mem,0xcb,3)==bytes.fromhex('028524'),"USB ISR vector differs from known original SDK target"
    previous=PINNED["usb_bridge"][0].read_bytes()
    assert sha256(previous).hexdigest()==PINNED["usb_bridge"][1]
    sdk=load_ihex(previous)
    assert all(mem.get(a)==v for a,v in sdk.items() if a>=0x8524),"SDK ISR and downstream code modified"

    for bank in range(4):
        for entry,target,mode,data in ((0x3800,0x833c,'tx',0x58),(0x3900,0x8314,'rx',0xb1),
                                       (0x3a00,0x82ec,'ready',0),(0x3a00,0x82ec,'ready',1)):
            c=MCS51(mem,0x27e0)
            c.iram[:]=bytes((i*73+31+bank)&255 for i in range(256))
            c.write(0xd0,0xc4|(bank<<3))
            c.write(0xe0,0x98)
            c.parity()
            c.write(0xf0,0x3e)
            c.dptr=0x47ce
            c.write(0xa8,0x35) # BASIC IRQ context: EA=0 and individual bits distinct from C.
            c.write(0xaf,0x61) # IE2 non-USB enables retained.
            c.write(0xba,0x12)
            c.write(0x81,0x7b)
            c.iram[c.rreg(5)]=data
            c.xram[0x7000:0x7100]=bytes((i*43+23)&255 for i in range(256))
            c.xram[0x7271]=0x91
            c.xram[0x735f:0x7363]=b'\x73\x54\x76\x63'
            expect_ram=bytes(c.iram[:0x7c])+bytes(c.iram[0x85:])
            expect_sfr=bytearray(c.sfr)
            if mode=='rx':
                expect_sfr[0xe0]=data&0x7f
                expect_sfr[0xd0]=(expect_sfr[0xd0]&254)|(expect_sfr[0xe0].bit_count()&1)
            if mode=='ready':
                expect_sfr[0xd0]=(expect_sfr[0xd0]&0x7f)|(0x80 if data else 0)
            def shim(t):
                assert t.read(0xa8)==0x80 and t.read(0xaf)==0xe1 and t.read(0x81)==0x82
                assert t.read(0xba)==0x91 and t.read(0xe3)==0 and t.read(0xd0)&0x18==0
                if mode=='tx': assert t.xram[0x72fc]==data
                else: t.xram[0x72fc]=data
                for i in range(256):
                    if i not in (0x81,0x82): t.iram[i]^=0xae
                t.dptr=0xeeff
                t.write(0xe3,0x29)
                t.write(0xba,0xb3)
                t.write(0xe0,0x25)
                t.write(0xf0,0xeb)
                t.write(0xd0,0xdc)
                t.ret()
            c.hooks[target]=shim
            c.call(entry)
            c.until(lambda t:t.pc==0x27e0,12000)
            assert c.hits.get(target)==1, (bank,mode,c.hits)
            assert c.sfr==expect_sfr,(bank,mode,[(hex(i),a,b) for i,(a,b) in enumerate(zip(c.sfr,expect_sfr)) if a!=b])
            assert bytes(c.iram[:0x7c])+bytes(c.iram[0x85:])==expect_ram,(bank,mode,"BASIC IRAM disturbed")
            assert c.xram[0x735f:0x7363]==b'\x73\x54\x76\x63',(bank,mode,"shadow disturbed")
            assert c.xram[0x7271]==0xb3,(bank,mode,"SDK P_SW2 not retained")
    print("PASS startup shadow zeroing, byte-exact known USB ISR payload, and 16 USB wrapper ABI IRQ contexts")


def low_page_contract(mem, orig):
    assert at(mem,0x5000,0x100)==at(orig,0,0x100),"relocated low page differs from original"
    for a,expected in ((0x1215,0x5000),(0x1231,0x5060),(0x6d47,0x5050)):
        original=bytes((0x90,0,expected&255))
        patched=bytes((0x90,expected>>8,expected&255))
        assert at(orig,a,3)==original and at(mem,a,3)==patched, f"bad relocated lookup pointer at {a:04X}"
    assert at(orig,0xcb,3)==bytes.fromhex('190f8a') and at(mem,0xcb,3)==bytes.fromhex('028524')
    c=MCS51(mem,0x1215)
    for i in range(256):
        c.pc=0x1215
        c.write(0xe0,i)
        c.step()
        c.step()
        assert c.pc==0x1219 and c.read(0xe0)==orig[i],f"MOVC relocation differs for index {i:02X}"
    print("PASS 256-byte low-page copy, three lookup base relocations, and all 256 actual MOVC reads")

def timer_interleave(mem):
    """A Timer0 IRQ can preempt BASIC DPTR swaps when CLOCK is enabled."""
    assert at(mem,0x000b,3)==bytes.fromhex('c0d020')
    c=MCS51(mem,0x27e0)
    c.write(0x81,0x50)
    c.write(0xa8,0x82)     # IE.EA + ET0, EUSB separately masked.
    c.write(0xaf,0x00)
    c.putbit(0x2e,True)    # Legacy CLOCK enabled flag, choosing 6CFE not external 400B.
    c.write(0xe0,0x97)
    c.write(0xd0,0x5c)
    c.write(0xf0,0x2f)
    c.parity()
    c.iram[0],c.iram[1],c.iram[0x47]=0x76,0x91,0x11
    c.dptr=0x4b3c
    c.xram[0x7360:0x7362]=bytes.fromhex('e12d')
    c.call(0x3400)
    preempted=0
    while c.pc!=0x27e0 and preempted<100:
        p=c.pc
        sp=c.read(0x81)
        psw,b,a,dptr=c.read(0xd0),c.read(0xf0),c.read(0xe0),c.dptr
        c.call(0x000b)   # Same two-byte return frame as a core's interrupt entry.
        c.until(lambda cpu:cpu.pc==p,50)
        assert (c.read(0x81),c.read(0xd0),c.read(0xf0),c.read(0xe0),c.dptr)==(sp,psw,b,a,dptr)
        c.step()
        preempted+=1
    assert preempted<100 and c.pc==0x27e0
    assert c.dptr==0x2de1 and c.xram[0x7360:0x7362]==bytes.fromhex('3c4b')
    assert c.iram[0]==0x76 and c.iram[1]==0x91 and c.iram[0x47]==0x11+preempted
    print(f"PASS actual Timer0 ISR inserted at every {preempted} instruction boundaries of DPTR exchange")

def guard_contract(mem):
    """Execute the final machine-level ranges, not the builder's predicates."""
    if at(mem,0x0935,3)!=bytes.fromhex('023600'):
        print("SKIP guard checks: explicit offline integration image predates final safety guards")
        return False
    cases=(
        (0x3600,0x0300,0x6f01,(0x056f,)),
        (0x3630,0x0200,0x7000,(0x3400,)),
        (0x3660,0x0000,0x7000,(0x3400,)),
        (0x3690,0x0200,0x6ffb,(0x1263,)),
        (0x36c0,0x0000,0x6ffb,(0x0fd7,)),
    )
    setup=0x10f8
    pairs=0
    for gate,low,high,allowed in cases:
        c=MCS51(mem,gate)
        # Numeric argument parser has already populated R3:R1 at the bounds check.
        # The ST@/LD@ leaf includes a leading parser call; preserve its modeled contract.
        c.hooks[setup]=lambda t:t.ret()
        endpoints={0x3730,*allowed}
        for ptr in sorted({0,1,0x1ff,0x200,0x2ff,0x300,0x6efb,0x6eff,0x6f00,0x6f01,
                           0x6ffa,0x6ffb,0x6fff,0x7000,0x7360,0x7400,0xffff,
                           (low-1)&65535,low,high-1,high,(high+1)&65535}):
            c.pc=gate
            c.write(0x81,0x50)
            c.write(0xe0,0x96)
            c.write(0xd0,0xc4)
            c.iram[1],c.iram[3]=ptr&255,ptr>>8
            c.until(lambda t:t.pc in endpoints,75)
            assert (c.pc in allowed)==(low<=ptr<high),(hex(gate),hex(ptr),hex(c.pc))
            if c.pc==0x3730:
                assert c.read(0xe0)==0x96 and c.read(0xd0)==0xc4 and c.read(0x81)==0x50
            pairs+=1
    print(f"PASS {pairs} assembled protected-XRAM boundary vectors")
    return True

def prompt_tests(mem,start,bridge,match,rd2=False,native=True,guarded=False):
    c=MCS51(mem,start,rd2=rd2)
    pipe=Pipe(c,bridge,native)
    pipe.wait_for_input()
    print("cold transcript:",repr(bytes(pipe.t)))
    assert match in pipe.t and b"READY" in pipe.t,bytes(pipe.t)
    tests=(
      (b"PRINT 2+3\r",rb"(?m)[ \t]5(?:[ \t]|\r|\n)"),
      (b"PRINT 123+456\r",rb"(?m)[ \t]579(?:[ \t]|\r|\n)"),
      (b"10 FOR I=1 TO 3\r",None),
      (b"20 PRINT I\r",None),
      (b"30 NEXT I\r",None),
      (b"LIST\r",rb"(?is)10\s+FOR.+20\s+PRINT.+30\s+NEXT"),
      (b"RUN\r",rb"(?s)[ \t]1(?:[ \t]|\r|\n).*[ \t]2(?:[ \t]|\r|\n).*[ \t]3(?:[ \t]|\r|\n)"),
      (b"20 PRINT I*10\r",None),
      (b"RUN\r",rb"(?s)[ \t]10(?:[ \t]|\r|\n).*[ \t]20(?:[ \t]|\r|\n).*[ \t]30(?:[ \t]|\r|\n)"),
      (b"NEW\r",None),
      (b"LIST\r",None),
      (b"PRINT 6*7\r",rb"(?m)[ \t]42(?:[ \t]|\r|\n)"),
    )
    tests+=(
      (b"10 DATA 2,3\r",None),
      (b"20 READ X,Y\r",None),
      (b"30 PRINT X+Y\r",None),
      (b"RUN\r",rb"(?m)[ \t]5(?:[ \t]|\r|\n)"),
    )
    for i,(line,expect) in enumerate(tests):
        reply=pipe.line(line)
        print(f"{line!r} -> {reply!r}")
        assert not re.search(rb"ERROR|MEMORY FULL",reply,re.I),(line,reply)
        if expect: assert re.search(expect,reply),(line,reply,expect)
        if i==10: assert b"FOR" not in reply and b"NEXT" not in reply,reply
    if guarded:
        pipe.line(b"XBY(512)=65\r")
        response=pipe.line(b"PRINT XBY(512)\r")
        assert re.search(rb"[ \t]65(?:[ \t]|\r|\n)",response),response
        for probe in (b"XBY(29536)=99\r", b"PRINT XBY(29536)\r", b"MTOP=29536\r"):
            response=pipe.line(probe)
            print(f"{probe!r} -> {response!r}")
            assert b"XRAM ADDRESS OUT OF RANGE" in response and b"READY" in response,(probe,response)
            assert int.from_bytes(c.xram[0x7360:0x7362],"little")!=99
        reply=pipe.line(b"PRINT XTAL\r")
        print(f"PRINT XTAL -> {reply!r}")
        assert re.search(rb"[ \t]40000000(?:[ \t]|\r|\n)",reply),reply
        reply=pipe.line(b"CLOCK 1\r")
        assert b"ERROR" not in reply
        reply=pipe.line(b"PRINT TIME\r")
        assert re.search(rb"[ \t]0(?:[ \t]|\r|\n)",reply),reply
        def one_second(cpu):
            del cpu.steps[0x3900]
            assert cpu.read(0xa8)==0x82 and not cpu.read(0xaf)&0x80 and cpu.bit(0x2e)
            cpu.iram[0x47]=199 # Advance to last of 200 sub-second ticks for this actual ISR.
            following=cpu.pc
            cpu.call(0x000b)
            cpu.until(lambda m:m.pc==following,50)
            assert cpu.iram[0x47]==0 and cpu.iram[0x49]==1
        c.steps[0x3900]=one_second
        reply=pipe.line(b"PRINT TIME\r")
        print(f"PRINT TIME after actual Timer0 ISR -> {reply!r}")
        assert re.search(rb"[ \t]1(?:[ \t]|\r|\n)",reply),reply
        reply=pipe.line(b"CLOCK 0\r")
        assert b"ERROR" not in reply
        for cmd in (b"PROG\r",b"PGM\r",b"ROM\r"):
            reply=pipe.line(cmd)
            print(f"{cmd!r} -> {reply!r}")
            assert b"NOT AVAILABLE ON AI8051U" in reply and b"READY" in reply,(cmd,reply)
        reply=pipe.line(b"XBY(28672)=1\r")
        assert b"XRAM ADDRESS OUT OF RANGE" in reply and b"READY" in reply,reply
        reply=pipe.line(b"PRINT 2+3\r")
        assert re.search(rb"[ \t]5(?:[ \t]|\r|\n)",reply),reply
    print(f"PASS interpreter console: {len(tests)+(15 if guarded else 0)} transactions; {c.count} firmware instructions, no actual USB traffic")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path,nargs='?',default=HERE/"out/Ai8051U-BASIC52-v1.4beta4-USB.hex")
    p.add_argument('--primitives-only',action='store_true')
    p.add_argument('--v131-control',action='store_true')
    p.add_argument('--start',type=lambda s:int(s,0),default=None)
    p.add_argument('--put',type=lambda s:int(s,0),default=0x833c)
    p.add_argument('--get',type=lambda s:int(s,0),default=0x8314)
    p.add_argument('--ready',type=lambda s:int(s,0),default=0x82ec)
    args=p.parse_args()
    if args.v131_control:
        args.input=ROOT/"ports/v1.31/out/Ai8051U-BASIC52-v1.31-USB.hex"
    raw=args.input.read_bytes()
    print(f"{args.input.name} SHA-256 {sha256(raw).hexdigest()}")
    mem=load_ihex(raw)
    if args.v131_control:
        prompt_tests(mem,args.start or 0x3000,(args.put,args.get,args.ready),b"V1.31")
    else:
        data=PINNED["upstream"][0].read_bytes()
        assert sha256(data).hexdigest()==PINNED["upstream"][1]
        orig=load_ihex(data)
        dptr_swap(mem,0x3400)
        switch_sites(mem,orig)
        if not args.primitives_only:
            low_page_contract(mem,orig)
            bridge_contract(mem)
            timer_interleave(mem)
            guarded=guard_contract(mem)
            prompt_tests(mem,args.start or 0x3b00,(args.put,args.get,args.ready),b"V1.4",guarded=guarded)
if __name__=='__main__':
    main()
