#!/usr/bin/env python3
"""Reproducible native 8051 image. No serial access, flashing, or USB I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parent
UP = ROOT / 'upstream'
IN = ROOT.parent.parent / 'build-inputs'
OUT = ROOT / 'out'
TOOL = ROOT.parent / 'tools' / 'asem5113' / 'ASEMW.EXE'
PINNED = {
    UP / 'basic52-v131.asm': '2efa96badf509075de3c7632b09db0ef5bbc1dc52ecd33e3ca21a11a9ac320a9',
    UP / 'basic52-v131.hex': '746974d9b248f13978d38b8bef584ec590deea519211f4a7654e65f04609a3ae',
    UP / 'i2csfr.zip': '910142f0a5f2b0b76982c58b27ced90a21b83c234a489210c6b019ab322435e4',
    IN / 'v1.2a-pre-clock-rom.input': '0e9f543294f0e5d7781c387dde8545750aeb39f01b50e1f73445df956ffc784d',
    IN / 'usb-hooks-ihex.input': 'af622c8c31c4e98832a3fcb29d952c1952e0b1338ae03b9fc857d9361f341c2f',
    IN / 'usb-bridge-ihex.input': '9fd9d1fc9d35b36a730a51dca5a603c39036d71e8f6e55af4cb3cdea57ddc99e',
}


def require(test, message):
    if not test:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_hex(path):
    mem, base, eof = {}, 0, False
    for line in path.read_bytes().splitlines():
        if not line.strip():
            continue
        require(not eof and line[0] == 58, f'invalid Intel HEX framing: {path}')
        rec = bytes.fromhex(line[1:].decode('ascii'))
        require(len(rec) >= 5 and len(rec) == rec[0] + 5 and not (sum(rec) & 255), f'invalid length/checksum: {path}')
        off, kind, data = int.from_bytes(rec[1:3], 'big'), rec[3], rec[4:-1]
        if kind == 0:
            for i, byte in enumerate(data):
                addr = base + off + i
                require(addr < 0x10000 and addr not in mem, f'duplicate/out-of-range {addr:04X}: {path}')
                mem[addr] = byte
        elif kind == 1:
            require(not data and off == 0, f'invalid EOF: {path}')
            eof = True
        elif kind in (2, 4):
            require(len(data) == 2 and off == 0, f'invalid extended address: {path}')
            base = int.from_bytes(data, 'big') << (4 if kind == 2 else 16)
        else:
            require(kind in (3, 5) and len(data) == 4 and off == 0, f'unsupported record: {path}')
    require(eof and bool(mem), f'missing EOF/data: {path}')
    return mem


def dump(mem, start, end):
    return bytes(mem.get(a, 255) for a in range(start, end))


def put(mem, start, data):
    for i, b in enumerate(data):
        mem[start + i] = b


def patch(mem, start, before, after):
    before = bytes.fromhex(before) if isinstance(before, str) else before
    after = bytes.fromhex(after) if isinstance(after, str) else after
    require(len(before) == len(after) and dump(mem, start, start + len(before)) == before, f'patch mismatch 0x{start:04X}')
    put(mem, start, after)


def append(mem, part, name):
    ov = set(mem).intersection(part)
    require(not ov, f'{name} overlaps at {min(ov):04X}' if ov else '')
    mem.update(part)


def jump(target, opcode=2):
    return bytes((opcode, target >> 8, target & 255))


def write_hex(mem, path):
    def record(a, b):
        r = bytes((len(b), a >> 8, a & 255, 0)) + b
        return ':' + (r + bytes((-sum(r) & 255,))).hex().upper()
    rows = [record(a, dump(mem, a, a + 16)) for a in sorted({a & ~15 for a in mem})]
    path.write_bytes(('\n'.join(rows) + '\n:00000001FF\n').encode('ascii'))


def symbols(path):
    return {k: int(v, 16) for k, v in re.findall(r'^([A-Za-z_][A-Za-z_0-9]*)\s+CODE\s+([0-9A-F]+)\s', path.read_text(encoding='ascii', errors='replace'), re.M)}


def run_asem(source, target):
    subprocess.run([str(TOOL), str(source), str(target), str(target.with_suffix('.lst'))], cwd=ROOT, check=True)
    return read_hex(target), symbols(target.with_suffix('.lst'))


def base_port(rebuild_asm):
    orig = read_hex(UP / 'basic52-v131.hex')
    require(len(orig) == 8185 and max(orig) == 0x1fff, 'wrong upstream address layout')
    require(dump(orig, 0x1fd3, 0x1fe7) == b'*MCS-BASIC-52 V1.31*', 'wrong upstream banner')
    entry = {'CRST': 0x038b, 'CRS': 0x03de, 'BG1': 0x0426, 'BG3': 0x0467,
             'TXX': 0x075f, 'TEROT1': 0x0766, 'INCHAR2': 0x07a1, 'INCH1': 0x07aa,
             'CSTS2': 0x07d4, 'ICLR': 0x069a, 'TEST_USER': 0x17e0,
             'CPROG': 0x048a, 'PGU': 0x04f8, 'CERASE': 0x0500, 'ERROR': 0x188f,
             'ITRAP21': 0x087d, 'RCL': 0x0885, 'ATIM2': 0x14cd,
             'AT2CON': 0x14d3, 'ARCAP2': 0x14df}
    if rebuild_asm:
        asm, actual = run_asem(UP / 'basic52-v131.asm', OUT / 'original-v131.hex')
        require(dump(asm, 0, 0x2000) == dump(orig, 0, 0x2000), 'assembled V1.31 bytes differ from upstream HEX')
        require(all(actual.get(k) == a for k, a in entry.items()), 'assembled symbols differ from reviewed ABI')

    old = (IN / 'v1.2a-pre-clock-rom.input').read_bytes()
    hooks = read_hex(IN / 'usb-hooks-ihex.input')
    bridge_input = read_hex(IN / 'usb-bridge-ihex.input')
    mp = (IN / 'usb-bridge-map.input').read_text(encoding='ascii', errors='replace')
    isr = re.search(r'^C:\s+([0-9A-Fa-f]+)\s+_usb_isr\s', mp, re.M)
    require(isr is not None and int(isr[1], 16) == 0x8524, 'USB vector target mismatch')
    require(bridge_input.get(0x8000) is not None and bridge_input.get(0x8524) is not None, 'missing USB entry/ISR')
    require(all(0x3000 <= a < 0x3400 and hooks[a] == old[a] for a in hooks), 'old hook region differs from verified baseline')
    require(all(0x8000 <= a < len(old) for a in bridge_input), 'unexpected USB segment')
    bridge_diff = set(a for a in bridge_input if bridge_input[a] != old[a])
    require(bridge_diff == {0x83c3, 0x83c4}, f'unexpected difference in verified USB bridge: {sorted(bridge_diff)}')
    require(dump(bridge_input, 0x83c2, 0x83c5) == jump(0x3000) and old[0x83c2:0x83c5] == jump(0x5190), 'wrong bridge handoff')

    mem = orig.copy()
    # The hardware vector at CODE 0x00CB overlays parser data, not an old ISR.
    # Move the original page before applying reset/vector and consumer patches.
    put(mem, 0x5000, dump(orig, 0, 0x100))
    patch(mem, 0, '618b37', jump(0x5180))
    patch(mem, 0xcb, '08020a', jump(0x8524))
    patch(mem, 0x0f93, '900000', '905000')
    patch(mem, 0x0faf, '900057', '905057')
    patch(mem, 0x1948, '900047', '905047')
    # Do not activate the old serial port or treat C8H as Intel Timer 2.
    patch(mem, entry['CRST'], '75985a', 'd29900')
    patch(mem, 0x0394, '75c834', '000000')
    patch(mem, 0x03a2, '78ff', '787f')
    # Always use fresh RAM instead of a legacy external 0x8000 ROM header.
    begin, end = 0x03b7, entry['CRS']
    headercode = bytes.fromhex('7545007f00900000') + jump(end)
    patch(mem, begin, '908000e0c39431f545c2e2ffa3b1ba120885a3b1ba90005fe0900000b4a508e545c2e06404602c', headercode.ljust(end - begin, b'\0'))
    patch(mem, 0x03f8, 'bb7fef', 'bb6fef')
    patch(mem, entry['BG1'], 'e4f5c8', jump(entry['BG3']))
    patch(mem, entry['ICLR'], '301202c2aa53222032', '301202c2aa53222022')
    patch(mem, entry['TXX'], '3099fdc2998d99', jump(0x3100, 0x12) + jump(entry['TEROT1']) + b'\0')
    patch(mem, entry['INCHAR2'], '3098fde599c298c2e7', jump(0x3200, 0x12) + jump(entry['INCH1']) + b'\0' * 3)
    patch(mem, entry['CSTS2'], 'a29822', jump(0x3300))

    # External EEPROM commands were never a supported part of this board.
    # Fail explicitly rather than writing to the legacy MOVX region 8000H-BFFFH.
    eeprom, legacy_t2 = 0x51a0, 0x51a6
    patch(mem, entry['CPROG'], '900128', jump(eeprom))
    patch(mem, entry['PGU'], '75d018', jump(eeprom))
    patch(mem, entry['CERASE'], '7f407e00', jump(eeprom) + b'\0')
    # 8052 T2CON direct C8H is Ai8051U's P5, not a timer control register.
    # Cover expression reads and assignment writes, not only reset autobaud.
    patch(mem, entry['ITRAP21'], '8bcd89cc22', jump(legacy_t2) + b'\0' * 2)
    patch(mem, entry['RCL'], '8bcb89ca22', jump(legacy_t2) + b'\0' * 2)
    patch(mem, 0x088f, '89c822', jump(legacy_t2))
    patch(mem, entry['ATIM2'], 'aacda8cc80e1', jump(legacy_t2) + b'\0' * 3)
    patch(mem, entry['AT2CON'], 'e5c880da', jump(legacy_t2) + b'\0')
    patch(mem, entry['ARCAP2'], 'aacba8ca80cf', jump(legacy_t2) + b'\0' * 3)
    for a, msg in ((eeprom, b'EEPROM COMMAND NOT SUPPORTED"'),
                   (legacy_t2, b'LEGACY TIMER2 NOT SUPPORTED"')):
        msg_at = a + 0x30 if a == eeprom else 0x51f0
        code = jump(msg_at, 0x90) + jump(entry['ERROR'])
        append(mem, {a + i: b for i, b in enumerate(code)}, 'legacy guard code')
        append(mem, {msg_at + i: b for i, b in enumerate(msg)}, 'legacy guard message')

    # Patch only the verified assembly hook's old ROM return address.
    code = dump(hooks, 0x3000, 0x3100)
    old_target = jump(0x0389)
    require(code.count(old_target) == 1, 'ambiguous start-hook jump')
    hook_tail = 0x3000 + code.index(old_target)
    patch(hooks, hook_tail, old_target, jump(entry['CRST']))
    append(mem, hooks, 'USB hooks')
    append(mem, {a: old[a] for a in bridge_input}, 'verified USB bridge')
    stubs = {0x5180: bytes.fromhex('75950075960075a0fe028000'), 0x5190: bytes.fromhex('907519e070fd75a07f023000')}
    for a, stub in stubs.items():
        require(old[a:a + len(stub)] == stub, f'old reset/wait stub changed at {a:04X}')
        append(mem, {a + i: b for i, b in enumerate(stub)}, 'verified reset/wait stub')
    require(dump(mem, 0x5000, 0x5100) == dump(orig, 0, 0x100), 'page zero shadow changed')
    require(dump(mem, entry['BG3'], entry['BG3'] + 3) == b'\x90\x1f\xd3', 'banner selector changed')
    return mem, entry, hook_tail


def output(mem, name, entry, hook_tail):
    p = OUT / name
    binary = dump(mem, 0, max(mem) + 1)
    write_hex(mem, p.with_name(p.name + '.hex'))
    require(dump(read_hex(p.with_name(p.name + '.hex')), 0, len(binary)) == binary, 'HEX round trip mismatch')
    p.with_name(p.name + '.bin').write_bytes(binary)
    manifest = {'version': 'MCS-BASIC-52 V1.31', 'architecture': 'native MCS-51 8-bit',
                'files': {s: sha(p.with_name(p.name + s).read_bytes()) for s in ('.hex', '.bin')},
                'flash_span_bytes': len(binary), 'defined_bytes': len(mem),
                'original_symbols': {n: f'0x{a:04X}' for n, a in entry.items()},
                'reset_hook_tail': f'0x{hook_tail:04X}', 'USB_ISR': '0x8524',
                'disabled_legacy_operations': ['PROG', 'PGM', 'ERASE', 'TIMER2/T2CON/RCAP2 reads and writes'],
                'input_hashes': {str(k.relative_to(ROOT.parent.parent)).replace('\\', '/'): v for k, v in PINNED.items()},
                'validation': 'Static HEX, checksums, ROM map and USB payload; no flashing or MCU run.'}
    p.with_name(p.name + '.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='ascii')
    print(json.dumps(manifest, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--reassemble-original', action='store_true', help='Reassemble source and compare against the original HEX before porting')
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    for path, digest in PINNED.items():
        require(sha(path.read_bytes()) == digest, f'changed input: {path}')
    mem, symbols_map, hook_tail = base_port(args.reassemble_original)
    output(mem, 'Ai8051U-BASIC52-v1.31-USB', symbols_map, hook_tail)


if __name__ == '__main__':
    main()
