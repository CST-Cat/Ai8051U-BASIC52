"""Ai8051U V1.4 beta4 safety stage. Applies after the original port_plan map.

No device I/O. Main builder supplies patch(addr, old_bytes, new_bytes, reason)
and insert(addr, bytes, reason); call verify(..., require_usb=True) separately
after installing the inherited USB vector and bridge.
"""
from hashlib import sha256
from audit import PINNED, at, load_ihex, need, occurrences

DENY = 0x3550
SWAP = 0x3400
MTOP = 0x3600
XSTORE = 0x3630
XLOAD = 0x3660
ST_AT = 0x3690
LD_AT = 0x36C0
ALIAS = 0x36F0
COMMAND = 0x3710
RANGE_ERROR = 0x3730
RANGE_MESSAGE = 0x3740
LOW_WRITABLE = 0x0200
HIGH_XRAM = 0x7000
MTOP_MIN, MTOP_MAX = 0x0300, 0x6F00
FP_SIZE = 6

def long(op, target):
    return bytes((op, target >> 8, target & 255))

def jmp(target):
    return long(0x02, target)

def call(target):
    return long(0x12, target)

def checked_branch(buf, refs, op, label):
    buf.extend((op, 0))
    refs.append((len(buf)-1, label))

def finish(buf, refs, labels):
    for where, label in refs:
        delta = labels[label] - (where + 1)
        need(-128 <= delta <= 127, 'out of range relative branch')
        buf[where] = delta & 255
    return bytes(buf)

def limits(lower, upper, tail, prefix=b''):
    # R3:R1 holds the complete unsigned 16-bit address. Save PSW and ACC
    # because XBY assignments use A for their value and callers may use carry.
    # Return normally by tail-jumping into the original common accessor.
    need(lower & 255 == 0 and 0 < upper < 0x10000 and lower < upper, 'invalid guard bounds')
    buf = bytearray(prefix + b'\xC0\xD0\xC0\xE0\xEB')
    refs, labels = [], {}
    if lower:
        buf.extend((0xC3, 0x94, lower >> 8, 0xEB))
        # MOV A,R3 does not affect C, so the preceding SUBB result survives.
        checked_branch(buf, refs, 0x40, 'reject')
    buf.extend((0xC3, 0x94, upper >> 8))
    checked_branch(buf, refs, 0x40, 'accept')   # smaller page
    checked_branch(buf, refs, 0x70, 'reject')   # larger page
    if upper & 255:                           # same page; compare low part
        buf.extend((0xE9, 0xC3, 0x94, upper & 255))
        checked_branch(buf, refs, 0x40, 'accept')
    labels['reject'] = len(buf)
    buf.extend(b'\xD0\xE0\xD0\xD0' + jmp(RANGE_ERROR))
    labels['accept'] = len(buf)
    buf.extend(b'\xD0\xE0\xD0\xD0' + tail)
    return finish(buf, refs, labels)

def alias_gate():
    # AB=IDLE, AC=ST@, AD=LD@, AE=PGM, AF=RROM. Test before AB..AF
    # are biased into ordinary parser slots, where AE/AF collide with STEP/ELSE.
    return bytes.fromhex('b4ac028003b4ad05') + bytes.fromhex('24f9') + jmp(0x0A58) + jmp(DENY)

def command_gate():
    # A still holds the raw command token; mask only after proving F0..F9.
    buf = bytearray(b'\xB4\xF0\x00')
    refs, labels = [(2,'not_first')], {}
    checked_branch(buf, refs, 0x80, 'accept')
    labels['not_first'] = len(buf)
    checked_branch(buf, refs, 0x40, 'reject')
    buf.extend(b'\xB4\xFA\x00')
    refs.append((len(buf)-1,'not_upper'))
    checked_branch(buf, refs, 0x80, 'reject')
    labels['not_upper'] = len(buf)
    checked_branch(buf, refs, 0x40, 'accept')
    labels['reject'] = len(buf)
    buf.extend(jmp(DENY))
    labels['accept'] = len(buf)
    buf.extend(b'\x54\x0F' + jmp(0x0A65))
    return finish(buf, refs, labels)

def payloads():
    return {
        MTOP: (limits(MTOP_MIN, MTOP_MAX+1, bytes.fromhex('90010a12056f0205e3')), 'MTOP range; preserve original storage and CLEAR'),
        XSTORE: (limits(LOW_WRITABLE, HIGH_XRAM, call(SWAP)+bytes.fromhex('8b83')+jmp(0x6DE4)), 'XBY/ASC$ write bounded before swap or MOVX'),
        XLOAD: (limits(0, HIGH_XRAM, call(SWAP)+bytes.fromhex('8b83')+call(0x6DDB)+jmp(0x1949)), 'XBY/ASC$ read bounded before swap or MOVX'),
        ST_AT: (limits(LOW_WRITABLE, HIGH_XRAM-FP_SIZE+1, jmp(0x1263), call(0x10F8)), 'ST@ six bytes bounded before copying to user RAM'),
        LD_AT: (limits(0, HIGH_XRAM-FP_SIZE+1, call(0x0FD7)+jmp(0x126D), call(0x10F8)), 'LD@ six bytes bounded before copying from RAM'),
        ALIAS: (alias_gate(), 'allow guarded ST@/LD@, reject IDLE/PGM/RROM before token alias remap'),
        COMMAND: (command_gate(), 'bound command table to original F0..F9'),
        RANGE_ERROR: (long(0x90, RANGE_MESSAGE)+jmp(0x6C84), 'original BASIC ERROR/READY path'),
        RANGE_MESSAGE: (b'XRAM ADDRESS OUT OF RANGE"', 'BASIC-native RAM range error message'),
    }

def rejected(hex_old, target=DENY):
    n = len(bytes.fromhex(hex_old))
    need(n >= 3, 'replace complete entry')
    return jmp(target) + b'\x22' * (n-3)

# (address, upstream bytes, after-prior-plan expected bytes, final bytes, intent)
SPEC = []
def fixed(addr, old, new, why, *, planned=None):
    SPEC.append((addr, bytes.fromhex(old), bytes.fromhex(planned or old), new, why))
def deny(addr, old, why):
    fixed(addr, old, rejected(old), why)
def hook(addr, old, target, why, *, planned=None):
    fixed(addr, old, rejected(old, target), why, planned=planned)

hook(0x0935, '90010a12056f0205e3', MTOP, 'clamp MTOP to safe BASIC RAM before CLEAR')
hook(0x0A25, '05a28b83126de422', XSTORE, 'guard merged XBY and ASC$ write leaf', planned='31c78b83126de422')
hook(0x1803, '05a28b83126ddb021949', XLOAD, 'guard merged XBY and ASC$ read leaf', planned='31a08b83126ddb021949')
hook(0x1275, '11f880ea', ST_AT, 'replace ST@ only; leave shared float copy alone')
hook(0x1279, '11f8120fd780ed', LD_AT, 'replace LD@ only; leave shared float copy alone')
deny(0x0A17, '120affbb009ff722', 'disable all DBY writes to IRAM/legacy EEPROM before RHS')
hook(0x0A37, '24f9801d', ALIAS, 'guard original IDLE/ST@/LD@/PGM/RROM aliases')
fixed(0x6B4D, '540f120a65', call(COMMAND)+b'\x00'*2, 'reject malformed index before command table lookup')
hook(0x09F7, '302d0fb42000500a122070121150540f805c', 0x0A09, 'remove legacy external extension dispatch')

deny(0x0916, '121142c2e5b45809121150758fff0213c7758f000213c7', 'XTAL assignment and Atmel PLL/X2 SFR 8F')
deny(0x0962, '8bcd89cc22', 'TIMER2 write')
deny(0x096A, '8bcb89ca22', 'RCAP2 write')
deny(0x0975, '89c822', 'T2CON write would change Ai8051U P5')
deny(0x097B, '89a822', 'IE write would expose USB shared IRAM to IRQ')
deny(0x0981, '89b822', 'IP write would change target interrupt priorities')
deny(0x09B9, '898722', 'PCON write could stop the MCU/USB path')
deny(0x1965, 'aacda8cc80e1', 'TIMER2 read')
deny(0x196B, 'e5c880da', 'T2CON read')
deny(0x1977, 'aacba8ca80cf', 'RCAP2 read')
deny(0x188E, '1211ad', 'hard-block ONEX1 before side effects')
fixed(0x1893, '43a884', b'\x00'*3, 'remove legacy ONEX1 EA enable')
deny(0x6C50, '202f27c29643870120160b1021083010f412085840efd29622', 'hard-block IDLE and remove PCON.IDL write')

deny(0x6975, '1211b3', 'hard-block FPROG before original flash work')
deny(0x698D, '12115a', 'hard-block PROG before original flash work')
deny(0x6A8D, '75d018', 'hard-block PGM without switching the register bank')
deny(0x0829, 'd21d12048b', 'hard-block RROM before external ROM dispatch')
deny(0x6A3F, '7802c0e0', 'block common old flash-program wrapper before it reads/writes')
deny(0x0483, 'c21712048b', 'hard-block original ROM selector')
deny(0x6AAC, '51937a02', 'hard-block original XFER selector')

def verify_prerequisites(mem):
    for a, old_target in (
        (0x09BC, DENY), (0x1844, DENY), (0x6683, DENY), (0x6A5B, DENY),  # physical parts
    ):
        need(at(mem, a, 3) == jmp(old_target), f'legacy driver entry {a:04X} was not disabled by port plan')
    need(at(mem, 0x039A, 3) == jmp(0x03B6), 'Atmel startup T2CON/AUXR entry was not skipped')
    need(at(mem, 0x6DFB, 10).hex() == 'e58330e70374ff22e022',
         'logical absent-ROM reads must not resolve to USB executable CODE')
    for a in (0x0140, 0x014E, 0x0150, 0x0152, 0x0122, 0x0124, 0x0128, 0x012A):
        need(at(mem, a, 2) == DENY.to_bytes(2, 'big'), f'unguarded native command table slot {a:04X}')
    need(not any(a < 0x7000 for a in occurrences(mem, b'\x12\xFF\xF0')), 'legacy absolute Atmel IAP call survives')
    need(not any(mem.get(a) == 0x75 and mem.get(a+1) == 0xD2
                 for a in (0x09E7, 0x09EB, 0x09EE, 0x1853, 0x185B)), 'legacy EEPROM direct write survives')

def apply(mem, orig, patch, insert):
    verify_prerequisites(mem)
    placed = set()
    for a, (data, reason) in sorted(payloads().items()):
        segment = set(range(a, a+len(data)))
        need(not (segment & placed) and all(0x3600 <= i < 0x3800 and i not in mem for i in segment),
             f'safety code collision at {a:04X}')
        insert(a, data, reason)
        placed |= segment
    for a, old, planned, new, reason in SPEC:
        need(len(old) == len(new) and at(orig, a, len(old)) == old, f'wrong upstream signature {a:04X}')
        have = at(mem, a, len(old))
        need(have in (old, planned), f'unexpected prior bytes at {a:04X}: {have.hex()}')
        patch(a, have, new, reason)
    verify(mem, orig)

def verify(mem, orig, *, require_usb=False, wall_clock=False):
    verify_prerequisites(mem)
    for a, old, _, new, why in SPEC:
        need(at(orig, a, len(old)) == old, f'wrong original signature {a:04X}')
        need(at(mem, a, len(new)) == new, f'safety gate changed: {why} at {a:04X}')
    for a, (code, _) in payloads().items():
        need(at(mem, a, len(code)) == code, f'guard body changed: {a:04X}')
    for a, dest in ((0x08FE,0x0A25),(0x128D,0x1803)):
        need(at(mem, a, 3) == jmp(dest), f'missing protected alternate ASC$ entry {a:04X}')
    for a in (0x0050, 0x009A, 0x00B0, 0x00B2, 0x00BC, 0x0146, 0x0176, 0x0178, 0x017A, 0x017C):
        need(at(mem, a, 2) == at(orig, a, 2), f'unexpected interpreter dispatch change {a:04X}')
    if wall_clock:
        # Timer0 storage is separate from both IRAM contexts in this independently built variant.
        # Verify the concrete atomic read/write adapters, not merely a changed opcode.
        need(at(mem, 0x144E, 12) == jmp(0x3D40) + b'\x22' * 9, 'wall TIME read adapter changed')
        need(at(mem, 0x093E, 14) == bytes.fromhex('b4c50e') + jmp(0x3D60) + b'\x22' * 8,
             'wall TIME write adapter changed')
        need(at(mem, 0x000B, 3) == jmp(0x3C00), 'wall Timer0 vector changed')
    else:
        # Basic-context TIME just preserves the saved EA bit.
        need(at(mem, 0x144E, 12) == at(orig, 0x144E, 12), 'native TIME sample semantics changed')
        need(at(mem, 0x093E, 14) == at(orig, 0x093E, 14), 'native TIME storage semantics changed')
    if require_usb:
        b_path, b_sha = PINNED['v12a_final']
        bridge = b_path.read_bytes()
        need(sha256(bridge).hexdigest() == b_sha, 'wrong working USB reference')
        need(at(mem, 0x00CB, 3) == jmp(0x8524) and at(mem, 0x8000, len(bridge)-0x8000) == bridge[0x8000:],
             'USB vector or preserved 8000–A29E bridge differs')
        need(at(mem, 0x0030, 3) != at(orig, 0x0030, 3), 'external native call vector still exposed')

def selftest():
    p, sha = PINNED['upstream']
    raw = p.read_bytes()
    need(sha256(raw).hexdigest() == sha, 'unexpected firmware provenance')
    orig = load_ihex(raw)
    import json
    from audit import HERE
    mem = orig.copy()
    for change in json.loads((HERE/'port_plan.json').read_text())['changes']:
        a = int(change['addr'], 16)
        new = bytes.fromhex(change['after'])
        if change['before'] is not None:
            need(at(mem,a,len(new)).hex() == change['before'], 'port-plan baseline changed')
        mem.update({a+i:b for i,b in enumerate(new)})
    def pch(a, old, new, _):
        need(at(mem, a, len(old)) == old, 'patch precondition')
        mem.update({a+i:b for i,b in enumerate(new)})
    def ins(a, new, _):
        need(all(a+i not in mem for i in range(len(new))), 'insert collision')
        mem.update({a+i:b for i,b in enumerate(new)})
    apply(mem, orig, pch, ins)
    # This is verification of address predicates for all 16-bit input values,
    # not execution of firmware or a virtual machine.
    for lo, hi in ((MTOP_MIN, MTOP_MAX+1), (LOW_WRITABLE,HIGH_XRAM), (0,HIGH_XRAM),
                   (LOW_WRITABLE,HIGH_XRAM-FP_SIZE+1), (0,HIGH_XRAM-FP_SIZE+1)):
        for a in range(0x10000):
            h, l = a >> 8, a & 255
            need(((not lo or h >= lo >> 8) and (h < hi >> 8 or (h == hi >> 8 and l < hi & 255)))
                  == (lo <= a < hi), f'bad address predicate: {a:04X}')
    # Check branch destinations from the emitted helpers independently of the
    # ASCII descriptions, including original accessors on accepted paths.
    from audit import edge, LENS
    by_region = tuple((v[0], a) for a,v in payloads().items() if a in (MTOP,XSTORE,XLOAD,ST_AT,LD_AT,ALIAS,COMMAND))
    for code, a in by_region:
        linears = set()
        cursor = a
        while cursor < a+len(code):
            linears.add(cursor)
            cursor += LENS[mem[cursor]]
        need(cursor == a+len(code), f'guard terminates mid-instruction {a:04X}')
        fix = {ALIAS:{DENY,0x0A58}, COMMAND:{DENY,0x0A65}}
        ext = set()
        for x in linears:
            _, dst, _, _ = edge(mem, x)
            if dst is not None:
                need(not (a <= dst < a+len(code)) or dst in linears, f'bad guard branch at {x:04X}')
                if dst not in linears:
                    ext.add(dst)
        if a in fix:
            need(ext == fix[a], f'wrong branch endpoints at {a:04X}: {ext!r}')
        else:
            need(RANGE_ERROR in ext, f'missing range-error endpoint at {a:04X}')
    print('PASS: original checked patch signatures, EEPROM/IAP blockers, actual alternate ASC$ entries,')
    print('      SFR gates, shared TIME semantics, all address predicates, guard branch boundaries.')

if __name__ == '__main__':
    selftest()
