#!/usr/bin/env python3
"""Build the native Ai8051U BASIC-52 V1.1 USB HID image."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ROM_SHA = "4e5e01daa533119f4f7d153cc65d08b6ebdd849285513c3e342823a30b0d4065"
V12_SHA = "0e9f543294f0e5d7781c387dde8545750aeb39f01b50e1f73445df956ffc784d"
HOOK_SHA = "af622c8c31c4e98832a3fcb29d952c1952e0b1338ae03b9fc857d9361f341c2f"
USB_SHA = "9fd9d1fc9d35b36a730a51dca5a603c39036d71e8f6e55af4cb3cdea57ddc99e"
MAP_SHA = "8f0f8de2506294e867b880c9e55f386f9b4c63784873f0c49acce45efa2c7e86"
LEGACY_END = 0x2000
PAGE0_COPY = 0x5000
USB_VECTOR = 0x00CB
ERASED = 0xFF

def require(ok, why):
    if not ok:
        raise ValueError(why)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def verified(path, sha):
    data = path.read_bytes()
    require(digest(data) == sha, f"Unexpected input SHA-256: {path}")
    return data

def ihex(data):
    mem = {}
    done = False
    for line in data.decode("ascii").splitlines():
        line = line.strip()
        if not line:
            continue
        require(not done and line.startswith(":"), f"Unexpected HEX record: {line}")
        rec = bytes.fromhex(line[1:])
        size, addr, kind = rec[0], int.from_bytes(rec[1:3], "big"), rec[3]
        require(len(rec) == size + 5 and sum(rec) % 256 == 0, f"Bad HEX record: {line}")
        if kind == 0:
            for i, b in enumerate(rec[4:-1]):
                require(addr + i not in mem, f"Duplicate HEX byte: {addr+i:04X}")
                mem[addr + i] = b
        elif kind == 1:
            require(size == 0 and addr == 0, "Bad HEX EOF")
            done = True
        elif kind in (2, 4):
            require(size == 2 and rec[4:-1] == b"\0\0", "Non-16-bit HEX address")
        else:
            raise ValueError(f"Unsupported HEX record: {kind}")
    require(done, "Missing HEX EOF")
    return mem

def ashex(image):
    lines = []
    for offset in range(0, len(image), 16):
        data = image[offset:offset + 16]
        if all(b == ERASED for b in data):
            continue
        line = bytes((len(data), offset >> 8, offset & 255, 0)) + data
        lines.append(":" + (line + bytes((-sum(line) & 255,))).hex().upper())
    lines.append(":00000001FF")
    return ("\n".join(lines) + "\n").encode("ascii")

def span(mem, start, end):
    return bytes(mem.get(a, ERASED) for a in range(start, end))

def update(mem, addr, old, new, name):
    original = bytes.fromhex(old)
    replacement = bytes.fromhex(new)
    require(len(original) == len(replacement), f"Bad patch length: {name}")
    require(span(mem, addr, addr + len(original)) == original, f"Wrong baseline at {addr:04X}: {name}")
    mem.update({addr + i: b for i, b in enumerate(replacement)})

def merge_disjoint(dst, other, label):
    require(not (set(dst) & set(other)), f"Overlap: {label}")
    dst.update(other)

def map_symbol(text, symbol):
    m = re.search(r"^C:\s+([0-9A-Fa-f]+)\s+_" + re.escape(symbol) + r"\s", text, re.M)
    require(m is not None, f"USB build symbol missing: {symbol}")
    return int(m.group(1), 16)

def assemble(root, out):
    source = root / "vendor/basic52-v1.1.asm"
    verified(source, ROM_SHA)
    rom = out / "basic52-v1.1-original.hex"
    listing = out / "basic52-v1.1-original.lst"
    asm = root / "ports/tools/asem5113/ASEMW.EXE"
    subprocess.run([str(asm), str(source), str(rom), str(listing)], check=True, cwd=HERE)

def entry_matches(listing, label, addr):
    pattern = r"^\s*\d+:\s+" + f"{addr:04X}" + r"\b[^\r\n]*\b" + re.escape(label) + r":"
    require(re.search(pattern, listing, re.MULTILINE) is not None, f"Unexpected ASEM listing address for {label}")

def build(root, out):
    paths = {
        "rom_source": root / "vendor/basic52-v1.1.asm",
        "native_rom": out / "basic52-v1.1-original.hex",
        "working_v12": root / "build-inputs/v1.2a-pre-clock-rom.input",
        "working_hooks": root / "build-inputs/usb-hooks-ihex.input",
        "working_usb": root / "build-inputs/usb-bridge-ihex.input",
        "working_map": root / "build-inputs/usb-bridge-map.input",
    }
    verified(paths["rom_source"], ROM_SHA)
    baseline = verified(paths["working_v12"], V12_SHA)
    raw = paths["native_rom"].read_bytes()
    rom = ihex(raw)
    hooks = ihex(verified(paths["working_hooks"], HOOK_SHA))
    usb = ihex(verified(paths["working_usb"], USB_SHA))
    usb_map = verified(paths["working_map"], MAP_SHA).decode("utf-8")
    listing = (out / "basic52-v1.1-original.lst").read_text(encoding="ascii", errors="strict")
    layout = {"CRST":0x0387, "CRST1":0x039E, "CR0":0x03E3, "BG1":0x041C, "BG3":0x0437,
              "ICLR":0x0694, "TXX":0x0759, "TEROT1":0x0760, "INCHAR2":0x079B,
              "INCH1":0x07A4, "CSTS2":0x07D2, "XOP2":0x0FB2, "S_N":0x1FD3}
    for k,v in layout.items():
        entry_matches(listing,k,v)
    require(set(range(LEGACY_END))-set(rom) == {0x198D, 0x198E, 0x198F} and max(rom)==0x1FFF,
            "Unexpected BASIC-52 V1.1 ROM shape")
    require(b'*MCS-51(tm) BASIC V1.1*"' in span(rom,0,LEGACY_END), "Missing original V1.1 identity")
    require(max(hooks)<0x3400 and min(hooks)==0x3000 and min(usb)==0x8000 and max(usb)==0xA29E,
            "Unrecognized native hook/USB boundaries")
    isr = map_symbol(usb_map,"usb_isr")
    require(isr == 0x8524, "Unexpected USB IRQ destination")

    mem = dict(rom)
    merge_disjoint(mem,hooks,"8051 context hooks")
    merge_disjoint(mem,usb,"USB HID bridge")
    merge_disjoint(mem,{PAGE0_COPY+i:rom.get(i,ERASED) for i in range(256)},"V1.1 page-zero copy")

    changes = []
    def patch(addr, old, new, label):
        update(mem,addr,old,new,label)
        changes.append({"address":f"{addr:04X}","description":label,"before":old,"after":new})
    patch(0x0000,"618737","025180","Reset -> proven LED/USB startup")
    patch(0x0387,"75985a","d29900","Do not configure old UART; leave TI set")
    patch(0x039E,"78ff","787f","Clear BASIC lower IRAM only; upper 128 bytes are USB hook stack")
    old = "908000e0c39431f545c2e2ffa3b1b412088ba3b1b490005fe0"
    new = "7545cf7fcb7548007549007b007900d30203c9"
    new += "00" * ((len(old) - len(new)) // 2)
    patch(0x03B0,old,new,"No external ROM header; force clean RAM startup")
    patch(0x03F1,"bbe0ef","bb6fef","Cap BASIC XRAM probe at 0x6F00; reserve bridge memory")
    patch(0x041C,"e4fbf9","020437","Skip UART autobaud (USB start key already handled)")
    patch(0x069C,"32","22","ICLR is invoked as a foreground subroutine, not an ISR")
    patch(0x0759,"3099fdc2998d99","12310002076000","Output via USB; continue original formatting")
    patch(0x079B,"3098fde599c298c2e7","1232000207a4000000","Input via USB; continue original editing")
    patch(0x07D2,"a29822","023300","Input-available status via USB with Carry returned")
    patch(0x0F96,"900000","905000","Relocate operator precedence references")
    patch(0x0FB2,"900057","905057","Relocate operator jump table reference")
    patch(0x193F,"900047","905047","Relocate user entry table reference")
    patch(USB_VECTOR,"080801",f"02{isr:04x}","Ai8051U USB vector; displaced BASIC data preserved at 0x50CB")
    patch(0x3014,"020389","020387","Context wrapper -> V1.1 cold start address")
    patch(0x83C2,"023000","025190","Reuse final USB IN completion wait")
    for addr,n in ((0x5180,12),(0x5190,12)):
        merge_disjoint(mem,{addr+i:baseline[addr+i] for i in range(n)},"proven startup trampoline")
    image=span(mem,0,max(mem)+1)
    # Apart from the V1.1 entry operand, proven bridge bytes must match V1.2a exactly.
    require(image[0x3017:0x3400]==baseline[0x3017:0x3400], "Unexpected context-wrapper bytes")
    require(image[0x8000:]==baseline[0x8000:], "Unexpected change in established USB bridge")
    require(image[0x5180:0x519C]==baseline[0x5180:0x519C], "Unexpected startup trampoline")
    require(image[PAGE0_COPY:PAGE0_COPY+256]==span(rom,0,256), "Page-zero table corruption")
    require(image[0x03F1:0x03F4]==bytes.fromhex("bb6fef"), "BASIC / bridge RAM ownership check")
    result = ashex(image)
    roundtrip = ihex(result)
    require(max(roundtrip)<0x10000 and span(roundtrip,0,len(image))==image, "HEX roundtrip failed")
    (out/"ai8051u-basic52-v1.1.bin").write_bytes(image)
    (out/"ai8051u-basic52-v1.1.hex").write_bytes(result)
    report={"firmware":"Native Intel MCS-51 BASIC-52 V1.1 + Ai8051U USB HID",
            "sha256_hex":digest(result),"sha256_bin":digest(image),"flash_bytes":len(image),
            "usb_isr":f"{isr:04X}","legacy_rom_sha256":digest(span(rom,0,LEGACY_END)),
            "source_sha256":ROM_SHA,"input_hex_sha256":digest(raw),"listing_symbols":layout,
            "patches":changes,"physical_flash_or_test":False}
    (out/"verification.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print("PASS: ASEM V1.1 layout, patches, disjoint ranges, USB identity, relocated data and HEX checksum roundtrip")
    print(f"HEX {out/'ai8051u-basic52-v1.1.hex'}")
    print(f"SHA-256 {report['sha256_hex']}")
    print(f"BIN SHA-256 {report['sha256_bin']}")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--reuse-assembly",action="store_true",help="Skip ASEM; use existing original HEX and listing")
    ap.add_argument("--input-root",type=Path,default=ROOT,help="Checkout containing exact known-good baseline")
    ap.add_argument("--output",type=Path,default=HERE/"build",help="Output directory")
    args=ap.parse_args()
    root=args.input_root.resolve()
    out=args.output.resolve()
    if not out.is_relative_to(HERE):
        ap.error("Output must be contained in this port")
    out.mkdir(parents=True,exist_ok=True)
    if not args.reuse_assembly:
        assemble(root,out)
    build(root,out)

if __name__=="__main__":
    main()
