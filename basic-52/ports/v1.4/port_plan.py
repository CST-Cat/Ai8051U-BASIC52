"""Emit a v1.4 *review diff* to stdout. Deliberately no flash-image encoder."""
from hashlib import sha256
import json
from audit import PINNED, at, load_ihex, need, occurrences, trace

def ljmp(pc):
    return bytes((0x02, pc >> 8, pc & 0xff))

def acall(src, dst):
    need(((src+2) ^ dst) & 0xf800 == 0, "ACALL page violation")
    return bytes((0x11 | ((dst >> 3) & 0xe0), dst & 0xff))

def main():
    raw = PINNED["upstream"][0].read_bytes()
    need(sha256(raw).hexdigest() == PINNED["upstream"][1], "upstream mismatch")
    orig = load_ihex(raw)
    # Primary interpreter words, elementary expressions, editor commands, and CPU vectors.
    tables = [(0x50,0xd6),(0x118,0x12c),(0x12c,0x17e)]
    entries = [int.from_bytes(at(orig,a,2),"big")
               for start,stop in tables for a in range(start,stop,2)]
    need(all(a in orig for a in entries), "table does not hold upstream code pointers")
    roots = entries+[0,3,0xb,0x13,0x1b,0x23,0x2b,0x30,0x39,0x0473,0x0611,0x065b,
                 0x0774,0x07f1,0x0832,0x09bc,0x09f4,0x0d00,0x0d37,0x112d,0x1142,
                 0x1215,0x1949,0x6683,0x66aa,0x6a3f,0x6a5b,0x6ab8,0x6dfb]
    roots.extend(range(0x6000,0x601a,2))
    seen, indirect, edges = trace(orig,roots)
    switches = occurrences(orig,b"\x05\xa2")
    need(len(switches)==49 and all(a in seen for a in switches),
         "each raw pointer-switch signature must have a decoded code start")
    # Changes confined to an in-memory review copy. No IMG/HEX can be produced here.
    patches = []
    memory = dict(orig)
    changed_bytes = set()
    def put(a,new,why,expected=None,kind="replace"):
        if isinstance(new,str):
            new=bytes.fromhex(new)
        need(not(any(i in changed_bytes for i in range(a,a+len(new)))), f"overlapping plan at {a:04X}")
        if kind == "insert":
            need(all(i not in orig for i in range(a,a+len(new))), f"not blank at {a:04X}")
            before=None
        else:
            need(all(i in orig for i in range(a,a+len(new))), f"bad upstream range at {a:04X}")
            before=at(orig,a,len(new)).hex()
            if expected is not None:
                need(before==expected, f"unexpected bytes at {a:04X}")
        patches.append(dict(addr=f"{a:04X}",before=before,after=new.hex(),reason=why,kind=kind))
        for i,v in enumerate(new,a):
            changed_bytes.add(i)
            memory[i]=v
    # Prepare trampolines. Erase/deny complete regions before reusing old interior addresses.
    deny=0x3550
    swap=0x3400
    pads={0x0000:0x03a0,0x0800:0x09c7,0x1000:0x1145,0x1800:0x19a0,
          0x6000:0x6690,0x6800:0x6e10}
    blocked_ranges = []
    def block(a,b,entry,why,pad=None):
        # Absolute branch/possible computed entry into the interior is an explicit hard error here
        # for observed edges outside the range. Indirect non-table paths remain a review blocker.
        external = [(s, q) for q in range(a+1,b+1) for s,k in edges.get(q,())
                    if not a<=s<=b]
        table_entries=[e for e in entries if a<e<=b]
        need(not external and not table_entries, (why,"interior entry",external,table_entries))
        raw=bytearray(b"\x22"*(b-a+1))
        raw[:3]=ljmp(entry)
        if pad is not None:
            need(pad>=a+3 and pad+2<=b,"pad outside declared reclaimable block")
            raw[pad-a:pad-a+3]=ljmp(swap)
        put(a,raw,why)
        blocked_ranges.append((a,b))
    block(0x039a,0x03b5,0x03b6,"skip AT89 T2CON/AUXR setup and XRAM probe",pads[0])
    block(0x09bc,0x09f3,deny,"disable entire legacy DBY>=100 EEPROM-write path",pads[0x0800])
    block(0x1142,0x114d,0x3460,"relocate parser leaf; all observed callers target leaf entry",pads[0x1000])
    block(0x1844,0x1862,deny,"disable entire legacy DBY>=100 EEPROM-read path")
    block(0x6683,0x66a2,deny,"disable legacy last-ROM-program search",pads[0x6000])
    block(0x6a5b,0x6a8c,deny,"remove Atmel boot-ROM mapping and direct IAP call at FFF0")
    put(pads[0x1800],ljmp(swap),"empty aligned page trampoline",kind="insert")
    put(pads[0x6800],ljmp(swap),"empty high interpreter page trampoline",kind="insert")
    for a in switches:
        if any(s<=a<=e for s,e in blocked_ranges):
            continue
        put(a,acall(a,pads[(a+2)&0xf800]),"software logical DPTR switch",expected="05a2")
    put(0x3400, "c0e0c0f0c000c001858200858301907360e0f5f0e500f0a3e0c501f085f082850183d001d000d0f0d0e022",
        "provisional software exchange with XRAM 7360/7361; preserves observable ACC/B/PSW and banked registers",kind="insert")
    put(0x3460,"d2d31234008a83126decc2d322",
        "relocated parser leaf using an absolute call to logical DPTR exchange",kind="insert")
    put(deny,"903560026c84","use existing BASIC error display/outer loop",kind="insert")
    put(0x3560,b'NOT AVAILABLE ON AI8051U"',"interpreter-native quoted error message",kind="insert")
    put(0x6dfb,"e58330e70374ff22e022","logical ROM reads return erased bytes, unaffected by USB code at 8000",expected="e58330e703e49322e022")
    for addr,old,name in ((0x0140,"10a2","CALL"),(0x0148,"6d14","CLOCK"),(0x014e,"1093","ONTIME"),
                         (0x0150,"188e","ONEX1"),(0x0152,"0c9a","RETI"),
                         (0x0122,"698d","PROG"),(0x0124,"6aac","XFER"),
                         (0x0128,"0483","ROM"),(0x012a,"6975","FPROG")):
        put(addr,deny.to_bytes(2,"big"),f"temporary deny token {name} at native dispatch",expected=old)
    need(not occurrences(memory,b"\x12\xff\xf0"),"legacy Atmel boot call remains")
    need(not occurrences(memory,b"\x05\xa2"),"legacy DPS switch signature remains")
    need(at(memory,0,3)==bytes.fromhex("020391"),"review plan must not replace reset entry")
    print(json.dumps({
        "status":"NONFLASH_TRANSFORMATION_PLAN",
        "no_image_generated":True,
        "upstream_sha256":sha256(raw).hexdigest(),
        "input_dispatch_table_ranges_hex": [[f"{a:04X}", f"{b-1:04X}"] for a,b in tables],
        "trace_starts":len(seen),
        "still_indirect":[f"{a:04X}" for a in sorted(indirect)],
        "old_dptr_signatures":len(switches),
        "remaining_hardware_integration_blockers":[
            "ROM/PGM/RROM alternate aliases and unclassified direct SFR writes",
            "Except intentional USB boot handshake, forbid EA outside USB context; USB ISR currently shares IRAM",
            "Cold-start skip/autobaud and XRAM initialization; blank shadow at 7360/7361",
            "Remap real console TX/RX/ready and output/input redirects, then verify USB control state",
            "Patch hardware vector CB and audit all lookup tables crossing CB; no CB overwrite in this plan",
            "Prove direct and computed entries incl 6D55/control stack and writable pointer bounds",
            "Prove interpreter and wrapper stack bounds and validate on physical board only with permission"
        ],
        "changes":patches},indent=2,sort_keys=True))

if __name__=="__main__":
    main()
