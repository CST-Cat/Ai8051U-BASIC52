"""Verify swap/relocation encodings with the existing Windows ASEM-51; no firmware output."""
from hashlib import sha256
from pathlib import Path
import json
from subprocess import run
from tempfile import TemporaryDirectory
from audit import HERE, ROOT, load_ihex, need

SRC = """\
        ORG 03400H
        PUSH 0E0H
        PUSH 0F0H
        PUSH 00H
        PUSH 01H
        MOV  00H,082H
        MOV  01H,083H
        MOV  DPTR,#07360H
        MOVX A,@DPTR
        MOV  0F0H,A
        MOV  A,00H
        MOVX @DPTR,A
        INC  DPTR
        MOVX A,@DPTR
        XCH  A,01H
        MOVX @DPTR,A
        MOV  082H,0F0H
        MOV  083H,01H
        POP  01H
        POP  00H
        POP  0F0H
        POP  0E0H
        RET
        ORG 03460H
        SETB 0D3H
        LCALL 03400H
        MOV  083H,R2
        LCALL 06DECH
        CLR  0D3H
        RET
        ORG 03480H
        PUSH 0E0H
        MOV  A,082H
        XCH  A,0E4H
        MOV  082H,A
        MOV  A,083H
        XCH  A,0E5H
        MOV  083H,A
        POP  0E0H
        RET
        END
"""

def main():
    assembler=ROOT/"ports/tools/asem5113/ASEMW.EXE"
    expected=json.loads((HERE/"port_plan.json").read_bytes())
    planned={int(x["addr"],16):bytes.fromhex(x["after"]) for x in expected["changes"]}
    require={0x3400: planned[0x3400],0x3460: planned[0x3460],
             0x3480: bytes.fromhex("c0e0e582c5e4f582e583c5e5f583d0e022")}
    with TemporaryDirectory(prefix="asm-review-",dir=HERE) as directory:
        work=Path(directory)
        (work/"primitives.a51").write_text(SRC,encoding="ascii")
        call=run([str(assembler),"primitives.a51","primitives.objcheck","primitives.lst"],
                 cwd=work,capture_output=True,check=True)
        data=(work/"primitives.objcheck").read_bytes()
        memory=load_ihex(data)
        need(len(memory)==sum(map(len,require.values())),"unexpected helper code count")
        for a,v in require.items():
            need(bytes(memory[a+i] for i in range(len(v)))==v,f"helper mismatch at {a:04X}")
        print("helper-only verified:", len(memory), "bytes; temporary assembler output removed")
        for address,value in require.items():
            print(f"{address:04X}", value.hex(), sha256(value).hexdigest())
    # Pure data-model invariants, not an MCU simulator or software execution of the interpreter.
    for a,b in ((0,0),(0,0xffff),(0x7360,0x6fff),(0xffff,0x1150),(0xcb,0x8000)):
        state=(a,b)
        state=state[::-1]
        need(state==(b,a),"unexpected swap")
        state=state[::-1]
        need(state==(a,b),"swap must be an involution")

if __name__=="__main__":
    main()
