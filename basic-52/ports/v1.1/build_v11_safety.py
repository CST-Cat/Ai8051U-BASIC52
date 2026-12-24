#!/usr/bin/env python3
"""Build the V1.1 hardware-safety variant without modifying the first candidate."""
import argparse
import json
import sys

sys.dont_write_bytecode = True
import build_v11 as base

HEX = 'ai8051u-basic52-v1.1.hex'
BIN = 'ai8051u-basic52-v1.1.bin'
HEX_SHA = 'df5e7dfecfa11f72b4a733911736a0baf796f4204fb8ddbdb61adf9764211e27'
BIN_SHA = 'b8d00a740743987a2fef0d02e41d0f03dc9317add8ffec0768b11f16366826d0'
OUT = base.HERE / 'build-safety'
STEM = 'ai8051u-basic52-v1.1-safety'
EPROM = 0x51A0
TIMER2 = 0x51A6
ERROR = 0x1889

def addr(a):
    return a.to_bytes(2, 'big')

def ljmp(a):
    return b'\x02' + addr(a)

def gate(old, target):
    return (ljmp(target) + b'\0' * (len(bytes.fromhex(old)) - 3)).hex()

def build(rebuild_base):
    out = OUT
    src = base.HERE / 'build'
    if rebuild_base:
        # Even a complete ASEM rebuild never touches the original candidate.
        src = out / '_baseline'
        src.mkdir(parents=True, exist_ok=True)
        base.assemble(base.ROOT, src)
        base.build(base.ROOT, src)
    original_hex = base.verified(src / HEX, HEX_SHA)
    normal = base.verified(src / BIN, BIN_SHA)
    original = base.ihex(original_hex)
    base.require(base.span(original, 0, len(normal)) == normal, 'Baseline HEX/BIN mismatch')

    mem = dict(original)
    patches = {}
    def patch(at, old, new, reason):
        base.update(mem, at, old, new, reason)
        patches[at] = {'address': f'{at:04X}', 'before': old, 'after': new, 'reason': reason}

    # Intel 8052 T2CON (0xC8) selects P5 on Ai8051U, even at reset.
    patch(0x0390, '75c834', '000000', 'Never write Intel T2CON during ordinary startup')

    # Remove the entire voltage/pulse/GPIO implementation, not only keyword dispatch.
    # ERRLK is shared with ROM lookup; ZRO is also the interpreter's six-byte FP zero.
    start, end = 0x043F, 0x0516
    old = normal[start:end]
    base.require(base.digest(old) == 'a6868b50b0b12c530ee545ae4a7974952b83c9a7a4cda4cf2079a1525187ba6d',
                 'Changed EPROM section')
    erased = bytearray(len(old))
    eprom_entries = {
        0x043F: 'PG8',
        0x045A: 'FPROG command (CIPROG)',
        0x0461: 'PROG command (CPROG)',
        0x0466: 'CPROG1',
        0x0495: 'PG1 / user entry interface index 4',
        0x0498: 'PG101',
        0x049B: 'PG102',
        0x04D6: 'PG7',
        0x04F0: 'PG9',
        0x050C: 'PGM statement (PGU)',
    }
    for at in eprom_entries:
        erased[at-start:at-start+3] = ljmp(EPROM)
    for at, size in ((0x04D3,3), (0x04E0,6)):
        erased[at-start:at-start+size] = normal[at:at+size]
    patch(start, old.hex(), erased.hex(), 'Remove all legacy EPROM control/pulse code')

    # These bodies are reached via both parsed commands and absolute legacy entries.
    # Preserve the CJNE branches used by normal SFR names and TIMER0/1 unchanged.
    timer_entries = {
        0x0883: ('8bcd89cc22', 'TIMER2 write'),
        0x088B: ('8bcb89ca22', 'RCAP2 write (and legacy internal RCL)'),
        0x0895: ('89c822', 'T2CON write'),
        0x14B8: ('aacda8cc80e1', 'TIMER2 read'),
        0x14BE: ('e5c880da', 'T2CON read'),
        0x14CA: ('aacba8ca80cf', 'RCAP2 read'),
    }
    for at, (old, reason) in timer_entries.items():
        patch(at, old, gate(old, TIMER2), reason)

    for entry, message_at, msg in (
        (EPROM, 0x51B0, b'EPROM COMMAND NOT SUPPORTED"'),
        (TIMER2, 0x51D0, b'LEGACY TIMER2 NOT SUPPORTED"'),
    ):
        code = b'\x90' + addr(message_at) + ljmp(ERROR)
        patch(entry, 'ff' * len(code), code.hex(), 'Route to native BASIC ERROR/READY handler')
        patch(message_at, 'ff' * len(msg), msg.hex(), 'Native BASIC error message')

    image = base.span(mem, 0, len(normal))
    # Check actual dispatch pointers (not merely an occurrence of keyword text).
    dispatch = {0x0117:0x0461, 0x011F:0x045A, 0x016F:0x050C,
                0x004F:0x0495, 0x504F:0x0495, 0x50AB:0x14B8, 0x50AD:0x14BE, 0x50B3:0x14CA}
    for at, dest in dispatch.items():
        base.require(image[at:at+2] == addr(dest), f'Unrecognized dispatch pointer at {at:04X}')
    for at, name in eprom_entries.items():
        base.require(image[at:at+3] == ljmp(EPROM), 'EPROM entry not gated: ' + name)
    for at, (_, name) in timer_entries.items():
        base.require(image[at:at+3] == ljmp(TIMER2), 'Timer2 access not gated: ' + name)
    base.require(image[0x04E0:0x04E6] == b'\0' * 6 and image[0x1360:0x1363] == b'\x90\x04\xE0',
                 'Shared native floating-point zero must stay intact')
    base.require(image[0x04D3:0x04D6] == ljmp(ERROR), 'Shared ROM lookup error jump altered')
    base.require(image[0x00CB:0x00CE] == ljmp(0x8524), 'USB vector changed')
    both = {i for i,(a,b) in enumerate(zip(normal, image)) if a != b}
    expected = set()
    for at, p in patches.items():
        expected.update(at+i for i,(a,b) in enumerate(zip(bytes.fromhex(p['before']), bytes.fromhex(p['after']))) if a != b)
    base.require(both == expected, 'A difference escaped the audited patch set')
    base.require(image[0x8000:] == normal[0x8000:] and image[0x3000:0x51A0] == normal[0x3000:0x51A0],
                 'USB bridge, startup, hook or relocated table changed')
    output = base.ashex(image)
    check = base.ihex(output)
    base.require(max(check) == max(original) and base.span(check, 0, len(image)) == image, 'Safety HEX roundtrip failed')
    out.mkdir(parents=True, exist_ok=True)
    (out / (STEM + '.bin')).write_bytes(image)
    (out / (STEM + '.hex')).write_bytes(output)
    report = {
        'firmware': 'Native MCS-51 BASIC-52 V1.1 on Ai8051U',
        'variant': 'legacy hardware safety gates',
        'sha256_hex': base.digest(output),
        'sha256_bin': base.digest(image),
        'original_sha256_hex': HEX_SHA,
        'original_sha256_bin': BIN_SHA,
        'usb_isr': '8524 (unchanged)',
        'old_hardware_blocked': ['PROG', 'FPROG', 'PGM', 'EPROM programming user entry 4',
                                 'TIMER2 read/write', 'T2CON read/write', 'RCAP2 read/write'],
        'unmodified': ['normal BASIC tokens and expression code', 'shared FP zero', 'TIME/CLOCK/ON TIME (Timer0)',
                       'ROM/RROM/XFER semantics', 'USB HID bridge'],
        'boundary': 'Static checks only; not a sandbox for arbitrary CALL or explicit I/O.',
        'patches': list(patches.values()),
        'changed_binary_bytes': len(both),
        'physical_flash_or_test': False,
    }
    (out / 'verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    base.verified(base.HERE / 'build' / HEX, HEX_SHA)
    base.verified(base.HERE / 'build' / BIN, BIN_SHA)
    print(f'HEX {out / (STEM + ".hex")}')
    print(f'SHA256 {report["sha256_hex"]}')
    print(f'BIN SHA256 {report["sha256_bin"]}; exact binary delta: {len(both)} bytes')
    print('PASS: dispatch guards, native arithmetic zero, USB vector/bridge identity, HEX checksums, original artifact unchanged')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--rebuild-base', action='store_true', help='Run ASEM and the base build under build-safety/_baseline')
    build(parser.parse_args().rebuild_base)
