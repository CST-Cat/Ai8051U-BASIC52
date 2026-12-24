"""Read-only compatibility audit. No commands touch USB devices, bootloaders, or firmware."""
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PINNED = {
    "upstream": (HERE / "upstream/brd2.hex", "4cd732b4167fc4335dd854ae530e1392b3a22df49d13d8a9baa5a7f4b457b809"),
    "v12a_final": (ROOT / "build-inputs/v1.2a-pre-clock-rom.input", "0e9f543294f0e5d7781c387dde8545750aeb39f01b50e1f73445df956ffc784d"),
    "old_hooks": (ROOT / "build-inputs/usb-hooks-ihex.input", "af622c8c31c4e98832a3fcb29d952c1952e0b1338ae03b9fc857d9361f341c2f"),
    "usb_bridge": (ROOT / "build-inputs/usb-bridge-ihex.input", "9fd9d1fc9d35b36a730a51dca5a603c39036d71e8f6e55af4cb3cdea57ddc99e"),
}
PATTERNS = {
    0x0000: ("reset_entry", "020391"),
    0x00CB: ("page_zero_bytes_needed_by_parser_and_colliding_with_usb_vector", "190f8a"),
    0x0391: ("atmel_uart_timer_p5_auxr_startup", "75985a75891175885475c834758e10"),
    0x03A0: ("xram_probe_and_candidate_short_page_0_pad", "9006ff745af0e0"),
    0x03D3: ("startup_flash_metadata_8000", "908000126dfb"),
    0x041F: ("xram_probe_limit", "bbe0ed"),
    0x044F: ("pin_based_autobaud_requires_bypass", "e4fbf9780420b0fdd8fe"),
    0x0624: ("foreground_RETI_shared_failure_pattern", "32120628"),
    0x065B: ("read_line_switches_logical_dptr", "05a2900007a882"),
    0x07C3: ("uart_transmit_R5", "3099fdc2998d99"),
    0x0806: ("uart_receive_A", "3098fde599c298c2e7"),
    0x083E: ("uart_ready_C", "a29822"),
    0x09C4: ("atmel_EEPROM_write_driver", "05a2c0e0e5d220e0fb"),
    0x09E7: ("atmel_EEPROM_write_command_at_D2", "75d202f075d25075d2a0"),
    0x1142: ("linear_12_byte_parser_entry_for_relocation", "d2d305a28a83126decc2d322"),
    0x1215: ("page_zero_Movc_lookup", "90000093fc"),
    0x1231: ("page_zero_secondary_table", "9000602427120a65"),
    0x6683: ("ROM_program_scan_intersects_USB_8000_region", "908010126dfbb4550b"),
    0x6A5B: ("Atmel_IAP_wrapper", "c0a8c2afcec0e0"),
    0x6A74: ("Atmel_enable_boot_0xA2_b5_and_call_FFF0", "75a22012fff075a200"),
    0x6DFB: ("RAM_or_code_space_accessor", "e58330e703e49322e022"),
}
LENS = tuple(int(ch) for ch in "".join((
    "1231121111111111", "3231121111111111", "3211221111111111", "3211221111111111",
    "2223221111111111", "2223221111111111", "2223221111111111", "2221232222222222",
    "2221132222222222", "3221221111111111", "2221112222222222", "2221333333333333",
    "2221121111111111", "2221131122222222", "1211121111111111", "1211121111111111",
)))

def need(ok, why):
    if not ok:
        raise ValueError(why)

def raw(path):
    return path.read_bytes()

def load_ihex(data):
    memory, base, ended = {}, 0, False
    for line in data.decode("ascii").splitlines():
        if not line.strip():
            continue
        need(line[0] == ":" and not ended, "malformed Intel HEX or content after EOF")
        record = bytes.fromhex(line[1:])
        need(len(record) >= 5 and len(record) == record[0] + 5 and sum(record) % 256 == 0,
             "malformed Intel HEX record or checksum")
        offset, kind, payload = int.from_bytes(record[1:3], "big"), record[3], record[4:-1]
        if kind == 0:
            for i, value in enumerate(payload, base + offset):
                need(i not in memory, f"duplicate data address {i:04X}")
                memory[i] = value
        elif kind == 1:
            need(offset == 0 and not payload, "bad EOF")
            ended = True
        elif kind in (2, 4):
            need(len(payload) == 2 and offset == 0, "bad address base")
            base = int.from_bytes(payload, "big") << (4 if kind == 2 else 16)
        elif kind in (3, 5):
            need(len(payload) == 4 and offset == 0, "bad start record")
        else:
            raise ValueError(f"unknown Intel HEX type {kind}")
    need(ended, "missing Intel HEX EOF")
    return memory

def at(data, pos, n, fill=0xFF):
    return bytes(data.get(i, fill) for i in range(pos, pos+n))

def segments(memory):
    chunks = []
    for address in sorted(memory):
        if chunks and chunks[-1][1] + 1 == address:
            chunks[-1][1] = address
        else:
            chunks.append([address, address])
    return chunks

def occurrences(memory, pattern):
    return [a for a in sorted(memory) if all(memory.get(a+n) == p for n,p in enumerate(pattern))]

def edge(mem, pc):
    op = mem[pc]
    n = LENS[op]
    operands = at(mem, pc, n)
    fall = pc + n
    if op in (0x02, 0x12):
        return fall, int.from_bytes(operands[1:], "big"), op == 0x12, "absolute"
    if op & 0x1f in (0x01, 0x11):
        target = (fall & 0xf800) | ((op & 0xe0) << 3) | operands[1]
        return fall, target, bool(op & 0x10), "short_absolute"
    if op in (0x10,0x20,0x30,0x40,0x50,0x60,0x70,0x80,0xd5) or 0xb4 <= op <= 0xbf or 0xd8 <= op <= 0xdf:
        return fall, (fall + int.from_bytes(operands[-1:], "big", signed=True)) & 0xffff, op != 0x80, "relative"
    if op in (0x22,0x32,0x73) or op == 0xa5:
        return fall, None, False, "indirect" if op == 0x73 else "stop"
    return fall, None, True, "next"

def trace(mem, roots):
    queue = deque(roots)
    seen, indirect = set(), []
    direct = defaultdict(list)
    while queue:
        pc = queue.popleft()
        if pc in seen or pc not in mem:
            continue
        seen.add(pc)
        f, dst, next_ok, kind = edge(mem, pc)
        if dst is not None:
            direct[dst].append((pc, kind))
            queue.append(dst)
        if kind == "indirect":
            indirect.append(pc)
        if next_ok:
            queue.append(f)
    return seen, indirect, direct

def calls_into(direct, a, b):
    return [{"source": f"{p:04X}", "target": f"{q:04X}", "kind": k}
            for q in range(a,b+1) for p,k in sorted(direct.get(q,())) if not a <= p <= b]

def main():
    inputs, hashes = {}, {}
    for role, (path, expected) in PINNED.items():
        inputs[role] = raw(path)
        hashes[role] = sha256(inputs[role]).hexdigest()
        need(hashes[role] == expected, f"provenance mismatch: {role}")
    orig = load_ihex(inputs["upstream"])
    hooks = load_ihex(inputs["old_hooks"])
    bridge = load_ihex(inputs["usb_bridge"])
    prior = inputs["v12a_final"]
    need(segments(orig) == [[0,0x199f],[0x6000,0x6e04]], "unexpected interpreter memory map")
    need(not (orig.keys() & hooks.keys()) and not (orig.keys() & bridge.keys()), "raw segment collision")
    need(0x8000 in bridge and prior[0x8000:0x8003] == bytes.fromhex("028118"), "USB reset entry mismatch")
    need(prior[0xcb:0xce] == bytes.fromhex("028524"), "known working USB vector mismatch")
    signatures = {}
    for address,(name, expected) in PATTERNS.items():
        observed = at(orig, address, len(expected)//2).hex()
        need(observed == expected, f"{name} at {address:04X}: {observed} != {expected}")
        signatures[f"{address:04X}"] = dict(label=name, bytes=observed)
    incs = occurrences(orig, b"\x05\xa2")
    need(len(incs) == 49, "unexpected AUXR1 increment byte signature counts")
    need(occurrences(orig,b"\x12\xff\xf0") == [0x6a77], "unaccounted direct FFF0 signatures")
    # Drawn from reset vectors, inspected function starts, and 6000-6018 jump table.
    # An indirect JMP @A+DPTR is deliberately a traversal boundary, never a proof of reachability.
    roots = [0,3,0xb,0x13,0x1b,0x23,0x2b,0x39,0x0473,0x0611,0x065b,
             0x0774,0x07f1,0x0832,0x09bc,0x09f4,0x0d00,0x0d37,0x112d,0x1142,
             0x1215,0x1949,0x6683,0x66aa,0x6a3f,0x6a5b,0x6ab8,0x6dfb]
    roots += list(range(0x6000,0x601a,2))
    seen, indirect, incoming = trace(orig, roots)
    inventory = defaultdict(list)
    for address in incs:
        inventory[f"{(address+2)&0xf800:04X}"].append(dict(
            address=f"{address:04X}", reached_from_audit_roots=address in seen,
            adjacent_bytes=at(orig,address-2,8).hex()))
    placements = [
        (0x03a0,0x03a2,"inside removed startup probe, do not retain incoming startup edges"),
        (0x09c7,0x09c9,"inside disabled EEPROM write program, redirect its complete entry"),
        (0x1142,0x114d,"relocate complete leaf entry, then replace entry by LJMP"),
        (0x19a0,0x19a2,"empty same-page pad after 199F"),
        (0x6690,0x6692,"inside disabled ROM search, block all original entries before reuse"),
        (0x6e10,0x6e12,"empty high-region pad after 6E04"),
    ]
    result = dict(
      status="ANALYSIS_ONLY_NOT_BOOTABLE", input_sha256=hashes,
      upstream_file_bytes=len(inputs["upstream"]), upstream_code_bytes=len(orig),
      upstream_segments=[[f"{a:04X}",f"{b:04X}"] for a,b in segments(orig)],
      program_bridge_segments=[[f"{a:04X}",f"{b:04X}"] for a,b in segments(bridge)],
      decisive_signatures=signatures, original_dptr_increment_signature_total=len(incs),
      dptr_switches_by_acall_page=dict(inventory), static_trace_instruction_starts=len(seen),
      indirection_boundaries=[f"{x:04X}" for x in sorted(indirect)],
      placements=[dict(begin=f"{a:04X}",end=f"{b:04X}",rationale=t,
                       recorded_external_direct_edges=calls_into(incoming,a,b)) for a,b,t in placements],
      note="Coverage excludes computed dispatch; byte signatures may include non-code. Not a safety proof or firmware.")
    print(json.dumps(result, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
