#!/usr/bin/env python3
"""Build the independent native Ai8051U 8-bit BASIC-52/RD2 V1.4beta4 USB/HID port."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import audit
from audit import HERE,ROOT,at,need
import bridge_asm

TOOL=HERE.parent/"tools/asem5113/ASEMW.EXE"
STEM="Ai8051U-BASIC52-v1.4beta4-USB"

def b(v): return bytes.fromhex(v) if isinstance(v,str) else bytes(v)
def ljmp(a):return b"\x02"+a.to_bytes(2,"big")
def lcall(a):return b"\x12"+a.to_bytes(2,"big")
def digest(data):return sha256(data).hexdigest()

def assemble(asm_text,wall=False):
    with TemporaryDirectory(prefix="native-build-",dir=HERE) as td:
        p=Path(td)
        (p/"bridge.a51").write_text(asm_text,encoding="ascii",newline="\n")
        r=subprocess.run([str(TOOL),"bridge.a51","bridge.ihx","bridge.lst"],cwd=p,capture_output=True)
        if r.returncode:
            sys.stderr.buffer.write(r.stdout+r.stderr)
            raise RuntimeError("ASEM-51 bridge assembly failed")
        raw=(p/"bridge.ihx").read_bytes()
        code=audit.load_ihex(raw)
        need(all(0x3800<=x<(0x3e00 if wall else 0x3c00) for x in code),"bridge ASM outside allocation")
        for a in (bridge_asm.PUT,bridge_asm.GET,bridge_asm.READY,bridge_asm.START):
            need(a in code,f"missing ASM hook {a:04X}")
        return code

def records(mem):
    def line(addr,v):
        row=bytes((len(v),addr>>8,addr&255,0))+v
        return ":"+(row+bytes((-sum(row)&255,))).hex().upper()
    return ("\n".join(line(a,at(mem,a,16)) for a in sorted({a&~15 for a in mem}))+"\n:00000001FF\n").encode("ascii")

def pad(data,n,filler=b"\x22"):
    need(len(data)<=n,"code longer than reviewed patch range")
    return data+filler*(n-len(data))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--integration",action="store_true",help="temporary incomplete image for offline tests only")
    cli.add_argument("--wall-clock",action="store_true",help="separate Timer0 wall-clock clock candidate")
    args=cli.parse_args()
    need(not (args.integration and args.wall_clock),"wall-clock candidate requires complete guards")
    inputs={}
    for n,(p,h) in audit.PINNED.items():
        v=p.read_bytes()
        need(digest(v)==h,f"unexpected pinned {n}")
        inputs[n]=v
    original=audit.load_ihex(inputs["upstream"])
    old=audit.load_ihex(inputs["usb_bridge"])
    prior=inputs["v12a_final"]
    sdk_diff={a for a in old if old[a]!=prior[a]}
    need(sdk_diff=={0x83c3,0x83c4} and at(old,0x83c2,3)==ljmp(0x3000)
         and prior[0x83c2:0x83c5]==ljmp(0x5190),"pinned bridge identity or handoff changed")
    need(prior[0xcb:0xce]==ljmp(0x8524) and 0x8524 in old,"wrong known USB ISR")
    need(at(original,0x6c09,34)==b"*MCS-51(tm) BASIC V1.4.beta4/RD2*\"", "wrong original V1.4 beta4 banner")
    lower=json.loads(subprocess.check_output([sys.executable,"-B",str(HERE/"port_plan.py")]))
    need(lower["upstream_sha256"]==digest(inputs["upstream"]) and lower["old_dptr_signatures"]==49,
         "lower-level plan was not generated from pinned original")
    mem=dict(original)
    changes=[]
    def patch(addr,expected,new,reason):
        expect,value=b(expected),b(new)
        have=at(mem,addr,len(expect))
        need(len(expect)==len(value) and have==expect and all(addr+i in mem for i in range(len(expect))),
             f"{reason}: 0x{addr:04X}: expected {expect.hex()}, have {have.hex()}")
        new_scope(addr,value,reason,expected=expect)
    def new_scope(addr,data,reason,expected=None):
        data=b(data)
        need(addr>=0 and addr+len(data)<=0x10000,"bad code span")
        changes.append(dict(begin=f"{addr:04X}",before=expected.hex() if expected is not None else None,
                            after=data.hex(),reason=reason))
        mem.update((addr+i,x) for i,x in enumerate(data))
    def insert(addr,data,reason):
        data=b(data)
        need(not any(addr+i in mem for i in range(len(data))),f"insert collision {addr:04X}: {reason}")
        new_scope(addr,data,reason)
    def patch_block(start,end,guard,reason):
        body=at(original,start,end+1-start)
        patch(start,body,pad(guard,len(body)),reason)
    for op in lower["changes"]:
        a=int(op["addr"],16)
        # Retain CLOCK/TIME Timer0. The new bridge masks its own IE2 outside SDK state.
        # ONTIME, ONEX1, arbitrary native CALL and non-USB legacy paths remain disabled.
        if a==0x0148:
            continue
        if op["before"] is None: insert(a,op["after"],op["reason"])
        else:patch(a,op["before"],op["after"],op["reason"])

    # Preserve the original unmodified 0000-00FF parser and extension dispatch tables.
    insert(0x5000,at(original,0,256),"unaltered original page-zero tables")
    patch(0x0000,"020391",ljmp(0x5180),"boot known real USB SDK before interpreter")
    patch(0x00cb,"190f8a",ljmp(0x8524),"native Ai8051U USB hardware vector")
    patch(0x1215,"900000","905000","expression lookup reads preserved page")
    patch(0x1231,"900060","905060","operator dispatch reads preserved page")
    patch(0x6d47,"900050","905050","quarantine original CPU API table; preserve lookup data")
    patch(0x0030,"026d3e",ljmp(0x3550),"disable unmanaged machine extensions including indirect 6D55")
    # Leave Timer0's real vector at 0x000B for CLOCK/TIME. Other native interrupts are unsupported.
    for addr,op in ((0x0003,0x20),(0x0013,0x20),(0x001b,0xc0),
                   (0x0023,0xc0),(0x002b,0xc0)):
        patch(addr,bytes((op,)),b"\x32","disabled legacy interrupt entry (native RETI)")
    patch(0x0391,"75985a758911758854","d29900000000000000","do not initialize UART or legacy Timer1")
    patch(0x03b6,"902001e493b4aa03122090",pad(ljmp(0x03c1),11),"do not enter an external 2090 startup extension")
    patch_block(0x03d3,0x040e,b("7545007f00900000")+ljmp(0x040f),
                "cold start: no external ROM, in-chip RAM only")
    patch(0x041f,"bbe0ed","bb6fed","bound cold XRAM probe below SDK 7000 state")
    patch_block(0x0436,0x0469,ljmp(0x046a),"USB host already signaled start; skip pin autobaud and external ROM start")
    patch(0x0624,"32","22","foreground LCALL uses RET, never RETI")
    patch(0x0782,"ed302c05",ljmp(0x07c3)+b"\0","force USB output, not soft UART/extension")
    patch(0x07c3,"3099fdc2998d99",lcall(bridge_asm.PUT)+ljmp(0x07ca)+b"\0","native transmit byte in R5")
    patch(0x07f6,"303205",ljmp(0x0806),"force native USB receive, preserve blocking semantics")
    patch(0x0806,"3098fde599c298c2e7",lcall(bridge_asm.GET)+ljmp(0x080f)+b"\0"*3,"native receive in ACC")
    patch(0x0832,"303203",ljmp(0x083e),"force native USB ready test")
    patch(0x083e,"a29822",ljmp(bridge_asm.READY),"native USB readiness in Carry")
    patch(0x13c1,"901509",lcall(0x3580),"native nominal XTAL from unchanged SDK clock-divider setting")
    insert(0x3580,"c0e0c0d0907272e0b402059035a680039035a0d0d0d0e022","select 20 MHz only after existing SDK fallback divider 2, otherwise nominal 40 MHz; preserve A/PSW")
    insert(0x35a0,"880000000040880000000020","native BASIC BCD floats 40000000 and 20000000")
    patch_block(0x6d17,0x6d2a,ljmp(bridge_asm.CLOCK_CONTROL),"controlled BASIC Timer0 12T clock, USB IE2 still masked")
    patch(0x136f,"122078","000000","no external tokenizer directory")
    patch(0x68fa,"122078","000000","no external tokenizer hook")
    patch(0x6acd,"122048","000000","no external warm-start hook")
    # Unassembled fallback CLI is not a native image for a device; full guards are required by default.
    if not args.integration:
        import safety_guards
        safety_guards.apply(mem,original,patch,insert)
    # Register-overflow error goes to BASIC's native error/reset code, after disabling guest IRQ.
    insert(0x35c0,"c2af75a80075e3009035d0026c84","bridge stack guard; keep SDK masked")
    insert(0x35d0,b'STACK FULL BEFORE USB CALL"',"bridge stack guard message")

    if args.wall_clock:
        import wall_clock
        wall_clock.apply(patch)
    asm_text=bridge_asm.emit(wall=args.wall_clock)
    asm=assemble(asm_text,wall=args.wall_clock)
    for start,end in audit.segments(asm):
        insert(start,at(asm,start,end+1-start),"compiled full-IRAM native bridge ABI")
    for addr,stub,reason in (
        (0x5180,bytes.fromhex("75950075960075a0fe028000"),"verified USB bootstrap"),
        (0x5190,bytes.fromhex("907519e070fd75a07f023000"),"verified last-report wait, then full context handoff")):
        need(prior[addr:addr+len(stub)]==stub,f"pinned boot stub differs at {addr:04X}")
        if addr==0x5190: stub=stub[:-3]+ljmp(bridge_asm.START)
        insert(addr,stub,reason)
    append_bytes={a:prior[a] for a in old}
    for start,end in audit.segments(append_bytes):
        insert(start,at(append_bytes,start,end+1-start),"preserve previously working USB SDK byte-for-byte")

    need(all(mem[a]==prior[a] for a in old),"working USB payload altered")
    need(at(mem,0x5000,256)==at(original,0,256),"page-zero copy changed")
    need(at(mem,0,3)==ljmp(0x5180) and at(mem,0xcb,3)==ljmp(0x8524),"reset/vector mismatch")
    if args.wall_clock:
        need(at(mem,0x000b,3)==ljmp(wall_clock.TIMER0_ISR),"independent Timer0 vector is absent")
        need(at(mem,0x3b80,3)==ljmp(wall_clock.CLOCK_MANAGER),"independent CLOCK handler is absent")
        for start in (bridge_asm.PUT,bridge_asm.GET,bridge_asm.READY):
            need(bytes.fromhex("907277e06002d2a9") in at(mem,start,0x100),"SDK Timer0 mask is not conditional on active clock")
    else:
        need(at(mem,0x000b,3)==at(original,0x000b,3),"baseline Timer0 vector changed")
    low={a:x for a,x in mem.items() if a<0x2000 or 0x6000<=a<0x6e20}
    need(not audit.occurrences(low,b"\x12\xff\xf0"),"legacy Atmel IAP call remains")
    need(not audit.occurrences(low,b"\x05\xa2"),"legacy Atmel pointer switch remains")
    if not args.integration:
        safety_guards.verify(mem,original,require_usb=True,wall_clock=args.wall_clock)
    need(max(mem)<0xa300,"unexpected write span; no bootloader changes")
    need(at(mem,0x6c09,34)==b"*MCS-51(tm) BASIC V1.4.beta4/RD2*\"", "banner changed")

    path=HERE/("out-clock" if args.wall_clock else "out-dev" if args.integration else "out")
    path.mkdir(exist_ok=True)
    name=STEM+("-clock" if args.wall_clock else "-INTEGRATION-NOT-FOR-FLASH" if args.integration else "")
    image=at(mem,0,max(mem)+1)
    hx=records(mem)
    readback=audit.load_ihex(hx)
    need(at(readback,0,len(image))==image and all(readback[x]==y for x,y in mem.items())
         and all(y==0xff or x in mem for x,y in readback.items()),"HEX-to-BIN roundtrip mismatch")
    manifest={
        "status":"OFFLINE_INTEGRATION_NOT_FOR_FLASH" if args.integration else "NATIVE_CANDIDATE_NO_PHYSICAL_BOARD_TEST_IN_THIS_BUILD",
        "original_sha256":digest(inputs["upstream"]),"version":"MCS-51(tm) BASIC V1.4.beta4/RD2",
        "supported_port":"Ai8051U 8-bit native USB HID; existing 34BF:FF01",
        "usb_sha256_known_baseline":digest(inputs["usb_bridge"]),
        "hex_sha256":digest(hx),"bin_sha256":digest(image),"defined_bytes":len(mem),"flash_span_bytes":len(image),
        "xram_layout":{"interpreter":"0000..6FFF", "sdk_iram":"7000..70FF",
            "basic_iram":"7100..71FF","stack_psw2_clkdiv":"7270..7272","mailbox":"72FC",
            "dptr_shadow":"7360..7361","sdk_xram":"7400..7FFF"},
        "entrypoints":{"sdk_boot":"8000","usb_isr":"8524","boot_to_basic":"3B00",
            "native_start":"0391","put_R5":"3800","get_ACC":"3900","ready_C":"3A00"},
        "permanent_limits":["no AT89 flash/EEPROM", "no unchecked extensions, CALL, ONEX1, ONTIME or RETI BASIC commands",
            "no timer2/XTAL hardware writes","VT100 input must arrive as raw bytes"],
        "asm_sha256":digest(asm_text.encode("ascii")),"changes":changes}
    if args.wall_clock:
        manifest["clock"]={"timebase":"Ai8051U Timer0 mode 0 16-bit autoreload, 12T, 5 ms tick",
            "timer_vector":"000B -> 3C00", "state":"7274..7277", "ticker_during_sdk_calls":True,
            "nominal_40_mhz_reload":"BEE5","nominal_20_mhz_reload":"DF73",
            "time_access":"atomic snapshots/assignments; assignment clears fraction",
            "d215ea_baseline_not_overwritten":True}
    for ext,data in ((".hex",hx),(".bin",image),(".a51",asm_text.encode("ascii")),
                     (".json",(json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode("ascii"))):
        (path/(name+ext)).write_bytes(data)
    print(f"{path/(name+'.hex')}\n{manifest['hex_sha256']}\n{manifest['flash_span_bytes']} bytes, {len(changes)} asserted changes/regions")

if __name__=="__main__":
    main()
