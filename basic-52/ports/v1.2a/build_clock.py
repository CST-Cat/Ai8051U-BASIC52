#!/usr/bin/env python3
"""Rebuild independent native V1.2a clock firmware from the board-verified V1.2a."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
SHARED=HERE.parent/"v1.4"
STEM="Ai8051U-BASIC52-v1.2a-USB-clock"
BASE_BIN=ROOT/"build-inputs/v1.2a-pre-clock-rom.input"
BASE_HEX_SHA="2d1767c8739bfa5cd7b0d88f6aac71858e3ce24ae01cbed5d110b218c95b0d74"
PIN={
    BASE_BIN:"0e9f543294f0e5d7781c387dde8545750aeb39f01b50e1f73445df956ffc784d",
    SHARED/"audit.py":"4eaa9884b6c54e2ef3bc12c24fb7f2f0820fcd74074e5560e5fafc2c2c8d96a6",
    SHARED/"bridge_asm.py":"f5f9dac426d0c07e900f21981581b776b53bc762b94d075a9b14b381ae1809c2",
    SHARED/"wall_clock.py":"87c0853fc89759994d5289d3ba1b8939bf682bd8d8d4ab72fb0877acdee34d2f",
}
sys.path.insert(0,str(SHARED))
import audit, bridge_asm, wall_clock
from audit import at,load_ihex,need,segments

def digest(data):return sha256(data).hexdigest()

def baseline_hex(base):
    """Reconstruct the pinned historical IHEX in memory, never as a flashable file."""
    rows=[]
    for a in range(0,len(base),16):
        data=base[a:a+16]
        if all(v==0xff for v in data):continue
        rec=bytes((len(data),a>>8,a&255,0))+data
        rows.append(":"+(rec+bytes((-sum(rec)&255,))).hex().upper())
    rows.append(":00000001FF")
    raw=("\r\n".join(rows)+"\r\n").encode("ascii")
    need(digest(raw)==BASE_HEX_SHA,"historical IHEX reconstruction mismatch")
    return raw

def addr(a):return a.to_bytes(2,"big")
def jump(a):return b"\x02"+addr(a)
def call(a):return b"\x12"+addr(a)

def asm_body():
    value=bridge_asm.emit(wall=True)
    # Bind the same audited scheduler/clock to the distinct V1.2a native addresses.
    bindings={"    LJMP 00391H":"    LJMP 00389H",
              "        LJMP 0145AH":"        LJMP 01727H",
              "        LJMP 0085CH":"        LJMP 007E9H"}
    for template,actual in bindings.items():
        need(value.count(template)==1,f"shared bridge relocation anchor changed: {template}")
        value=value.replace(template,actual)
    guards = """\
        ORG 03600H
V12_XBY_WRITE:
        PUSH PSW_REG
        CJNE R3,#02H,V12_XBY_COMPARE_START
V12_XBY_COMPARE_START:
        JC V12_XBY_DENY
        CJNE R3,#070H,V12_XBY_COMPARE_END
V12_XBY_COMPARE_END:
        JNC V12_XBY_DENY
        POP PSW_REG
        MOV 0A0H,R3
        MOVX @R1,A
        RET
V12_XBY_DENY:
        POP PSW_REG
        LJMP 03680H

        ORG 03640H
V12_MTOP:
        PUSH PSW_REG
        CJNE R3,#03H,V12_MTOP_LOW
V12_MTOP_LOW:
        JC V12_MTOP_DENY
        CJNE R3,#06FH,V12_MTOP_HIGH
        CJNE R1,#00H,V12_MTOP_DENY
        SJMP V12_MTOP_OK
V12_MTOP_HIGH:
        JNC V12_MTOP_DENY
V12_MTOP_OK:
        POP PSW_REG
        MOV DPTR,#0010AH
        RET
V12_MTOP_DENY:
        POP PSW_REG
        LJMP 03680H
"""
    need(value.count("    END\n")==1, "could not append native V1.2a bounds")
    return value.replace("    END\n",guards+"    END\n")

def assemble(source):
    tool=ROOT/"ports/tools/asem5113/ASEMW.EXE"
    with TemporaryDirectory(prefix="asem-v12-",dir=HERE) as td:
        p=Path(td)
        (p/"bridge.a51").write_text(source,encoding="ascii",newline="\n")
        run=subprocess.run([str(tool),"bridge.a51","bridge.ihx","bridge.lst"],cwd=p,capture_output=True)
        if run.returncode:
            sys.stderr.buffer.write(run.stdout+run.stderr)
            raise RuntimeError("ASEM-51 could not assemble the shared native bridge")
        image=load_ihex((p/"bridge.ihx").read_bytes())
    need(all(0x3800<=a<0x3e00 or 0x3600<=a<0x3680 for a in image),"out-of-range native bridge")
    return image

def encode(mem):
    def one(a):
        r=bytes((16,a>>8,a&255,0))+at(mem,a,16)
        return ":"+(r+bytes((-sum(r)&255,))).hex().upper()
    return ("\n".join(one(a) for a in sorted({a&~15 for a in mem}))+"\n:00000001FF\n").encode("ascii")

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--native-xtal',action='store_true',help='report physical nominal XTAL without legacy PROM/UART derivations')
    args=cli.parse_args()
    inputs={p:p.read_bytes() for p in PIN}
    for p,h in PIN.items(): need(digest(inputs[p])==h,f"input changed: {p.name}")
    base=inputs[BASE_BIN]
    reference=load_ihex(baseline_hex(base))
    need(len(base)==41631 and at(reference,0,len(base))==base,"mismatched native baseline")
    rom=dict(enumerate(base)); patches=[]
    need(b"*MCS-51(tm) BASIC V1.2a*" in base[:0x2000],"wrong original native interpreter")
    need(base[0x3200:0x3300].count(bytes.fromhex("75a80053af7f"))==1,
         "could not verify the old C GET interrupt masking defect")
    def patch(a,o,n,name):
        o,n=bytes.fromhex(o) if isinstance(o,str) else bytes(o),bytes.fromhex(n) if isinstance(n,str) else bytes(n)
        have=at(rom,a,len(o))
        need(len(o)==len(n) and have==o,
             f"{name} at {a:04X}: expected {o.hex()}, got {have.hex()}")
        patches.append(dict(addr=f"{a:04X}",old=o.hex(),new=n.hex(),why=name))
        rom.update((a+i,v) for i,v in enumerate(n))
    def guard(a,o,target,name):
        if isinstance(o,str):o=bytes.fromhex(o)
        patch(a,o,jump(target)+b"\x22"*(len(o)-3),name)
    def insert(a,data,name):
        if isinstance(data,str):data=bytes.fromhex(data)
        patch(a,b"\xff"*len(data),data,name)
        reference.update((a+i,v) for i,v in enumerate(data))

    # BASIC itself is the same V1.2a verified on the physical board.
    patch(0x074e,"123100",call(bridge_asm.PUT),"native existing R5 transmitter enters new full-IRAM wrapper")
    patch(0x0790,"123200",call(bridge_asm.GET),"native original receive enters shared USB wrapper")
    patch(0x07c7,"023300",jump(bridge_asm.READY),"keep native C-ready convention with either clock state")
    patch(0x5199,"023000",jump(bridge_asm.START),"use full SDK/BASIC ownership separation after inherited IN-report wait")
    patch(0x000b,"c0d020",jump(wall_clock.TIMER0_ISR),"native Timer0 uses protected shared-state ISR")
    guard(0x07e5,"e548a949",wall_clock.TIME_COMPARE,"take consistent clock snapshot before original TIME compare")
    guard(0x08d7,"a2afc2af8b48894992af22",wall_clock.WRITE_TIME,"atomic TIME assignment independent of current IRAM")
    guard(0x171b,"a2afc2afc047aa48e54992af",wall_clock.READ_TIME,"native TIME read from shared wall-clock registers")
    guard(0x1912,"c2a9c22e500a5389f0d22e43a882d28c22",wall_clock.CLOCK_MANAGER,"Timer0 mode0 autoreload CLOCK controls")
    if args.native_xtal:
        patch(0x1637,"9017de",call(0x3580),"select the actual nominal clock literal from the existing SDK divider")
        insert(0x3580,"c0e0c0d0907272e0b402059035a680039035a0d0d0d0e022","deterministic 40/20 MHz XRAM divider selection")
        insert(0x35a0,"880000000040880000000020","native BASIC 40000000 and 20000000 literals")
        # 163A PUSHC leaves one value at TOS. Bypass AXTAL1 at its start, before extra copies
        # and legacy 16-bit PROM/UART/Timer0 calculations. POPAS 165E still stores CXTAL.
        guard(0x163c,"911a911c9006f2d165900128f1009017f0d16590012af100901157510fe9f404f54a",
              0x165e,"store CXTAL only; preserve original argument-stack balance")
        patch(0x0409,"9174","0000","skip cold legacy serial baud math; USB and independent Timer0 do not use it")
        patch(0x08c1,"02163c",jump(0x36b0),"physical XTAL value is read-only in the USB port")
        guard(0x0447,"d29575d000302ff7901f99021887",0x36b6,"route existing unsupported PROG/FPROG/PGM directly to native error with no pin action")
        insert(0x36b0,"9036c0021887","read-only physical XTAL diagnostic")
        insert(0x36b6,"9036e0021887","no EPROM hardware output")
        insert(0x36c0,b'XTAL SET BY HARDWARE"',"native clock frequency retained")
        insert(0x36e0,b'EPROM NOT SUPPORTED"',"native EPROM disable message")
    insert(0x35c0,"c2af75a80075e3009035d0021887","report bridge stack overflow through V1.2a native BASIC error")
    insert(0x35d0,b'STACK FULL BEFORE USB CALL"',"V1.2a stack guard message")

    # Protect the newly live SDK/clock scratch page from supported numeric XBY writes or a larger MTOP.
    # Don't silently remove other original V1.2a commands such as interpreted ONTIME.
    guard(0x0924,"8ba0f322",0x3600,"XBY write must not reach XRAM control/scratch pages")
    patch(0x08cb,"90010a",call(0x3640),"MTOP cannot point allocator past protected XRAM boundary")
    insert(0x3680,"903688021887","native V1.2a diagnostic for reserved XRAM")
    insert(0x3688,b'XRAM ADDRESS OUT OF RANGE"',"range diagnostic")

    source=asm_body()
    code=assemble(source)
    for start,end in segments(code):insert(start,at(code,start,end-start+1),"shared reviewed native ISR and USB/BASIC context wrappers")
    # Keep real V1.2a signatures and the complete USB SDK binary.
    need(at(rom,0,3)==base[:3] and at(rom,0xcb,3)==base[0xcb:0xce]==jump(0x8524),"known boot or USB vector changed")
    need(at(rom,0x8000,len(base)-0x8000)==base[0x8000:],"known USB SDK payload was changed")
    need(at(rom,0x5000,256)==base[0x5000:0x5100],"parser table copy changed")
    need(at(rom,0x000b,3)==jump(0x3c00) and at(rom,0x3b80,3)==jump(0x3c60),"wrong native Timer0 path")
    for entry in (bridge_asm.PUT,bridge_asm.GET,bridge_asm.READY):
        need(bytes.fromhex("907277e06002d2a9") in at(rom,entry,0x100),"SDK ET0 activation guard missing")
    final=at(rom,0,len(base))
    changed={i for i,(a,b) in enumerate(zip(final,base)) if a!=b}
    expected=set()
    for p in patches:
        a=int(p["addr"],16)
        old,new=bytes.fromhex(p["old"]),bytes.fromhex(p["new"])
        expected.update(a+i for i,(x,y) in enumerate(zip(old,new)) if x!=y)
    need(changed==expected,"an image difference escaped the audited patch set")
    logical=dict(reference)
    logical.update((a,final[a]) for a in changed)
    hx=encode(logical)
    readback=load_ihex(hx)
    need(at(readback,0,len(base))==final and all(v==0xff for a,v in readback.items() if a>=len(base)),
         "Intel HEX/BIN round-trip mismatch")

    out=HERE/("out-clock-native-xtal" if args.native_xtal else "out-clock")
    name=STEM+("-native-xtal" if args.native_xtal else "")
    out.mkdir(exist_ok=True)
    manifest={"BASIC":"MCS-51(tm) BASIC V1.2a","processor":"Ai8051U native 8-bit",
        "base_hex_sha256":BASE_HEX_SHA,"hex_sha256":digest(hx),"bin_sha256":digest(final),
        "flash_bytes":len(final),"changed_bytes":len(changed),"patches":patches,
        "clock":{"wall_data":"7274..7277","isr":"000B -> 3C00","mode":"12T Timer0/16-bit auto-reload 5ms",
                 "reload_40_mhz":"BEE5","reload_20_mhz":"DF73","ticks_in_native_sdk":True,
                 "legacy_XTAL_semantics_preserved":not args.native_xtal},
        "validation":"Reproducible build and static only in builder; physical board is not accessed."}
    for suffix,content in ((".hex",hx),(".bin",final),(".a51",source.encode("ascii")),
        (".json",(json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode("ascii"))):
        (out/(name+suffix)).write_bytes(content)
    print(out/(name+".hex"))
    print(digest(hx))
    print(len(final),"flash bytes;",len(changed),"verified changed bytes")

if __name__=="__main__":main()
