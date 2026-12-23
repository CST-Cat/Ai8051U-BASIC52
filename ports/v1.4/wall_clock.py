"""Native Ai8051U Timer0 clock shared between BASIC and a USB transport owner."""
TIMER0_ISR=0x3c00
CLOCK_MANAGER=0x3c60
SNAPSHOT=0x3d00
READ_TIME=0x3d40
WRITE_TIME=0x3d60
TIME_COMPARE=0x3da0
TICKS=0x7274
SECONDS_LOW=0x7275
SECONDS_HIGH=0x7276
ACTIVE=0x7277

def apply(patch):
    def ljmp(a): return b"\x02"+a.to_bytes(2,"big")
    def gate(where,old,target,reason):
        raw=bytes.fromhex(old)
        patch(where,raw,ljmp(target)+b"\x22"*(len(raw)-3),reason)
    gate(0x000b,"c0d020",TIMER0_ISR,"Timer0 hot vector independent of guest and SDK IRAM")
    gate(0x0858,"e548a949",TIME_COMPARE,"native TIME compare samples independently owned time")
    gate(0x0941,"a2afc2af8b48894992af22",WRITE_TIME,"atomic TIME assignment to shared clock")
    gate(0x144e,"a2afc2afc047aa48e54992af",READ_TIME,"TIME atomically samples independent timer page")

def asm():
    return r"""
; Ai8051U Timer0 mode 0 is 16-bit auto reload (not original Intel mode 0).
; Private XRAM timer state remains live while either full IRAM snapshot owns the CPU.
; In either context this ISR restores every register it changes. It touches no fixed
; IRAM addresses and never calls BASIC, returns via RETI, and leaves the SDK code alone.
        ORG 03C00H
WALL_T0:
        PUSH ACC_REG
        PUSH PSW_REG
        PUSH DPS_REG
        MOV DPS_REG,#00H
        PUSH 082H
        PUSH 083H
        CLR 08DH
        MOV DPTR,#07274H
        MOVX A,@DPTR
        INC A
        CJNE A,#0C8H,WALL_T0_FRACTION
        CLR A
        MOVX @DPTR,A
        INC DPTR
        MOVX A,@DPTR
        INC A
        MOVX @DPTR,A
        JNZ WALL_T0_DONE
        INC DPTR
        MOVX A,@DPTR
        INC A
        MOVX @DPTR,A
        SJMP WALL_T0_DONE
WALL_T0_FRACTION:
        MOVX @DPTR,A
WALL_T0_DONE:
        POP 083H
        POP 082H
        POP DPS_REG
        POP PSW_REG
        POP ACC_REG
        RETI

; Original BASIC CLOCK evaluator supplies Carry=1 to enable, 0 to stop.
; Timer0 clock follows the existing SDK source frequency selector: 40 or 20 MHz.
; Frequency / 12 / 200, nearest integer: 16667 or 8333 clocks per 5 ms tick.
        ORG 03C60H
WALL_CLOCK_CONTROL:
        PUSH IE_REG
        CLR EA_BIT
        PUSH ACC_REG
        PUSH 082H
        PUSH 083H
        PUSH P_SW2_REG
        CLR 0A9H
        CLR 08CH
        CLR 08DH
        CLR 02EH
        MOV DPTR,#07277H
        CLR A
        MOVX @DPTR,A
        JNC WALL_CLOCK_OFF
        INC A
        MOVX @DPTR,A
        ANL 08EH,#07FH
        ANL 089H,#0F0H
        ORL P_SW2_REG,#080H
        MOV DPTR,#0FEA0H
        CLR A
        MOVX @DPTR,A
        ANL P_SW2_REG,#07FH
        MOV DPTR,#07272H
        MOVX A,@DPTR
        CJNE A,#02H,WALL_CLOCK_40M
        MOV 08AH,#073H
        MOV 08CH,#0DFH
        SJMP WALL_CLOCK_START
WALL_CLOCK_40M:
        MOV 08AH,#0E5H
        MOV 08CH,#0BEH
WALL_CLOCK_START:
        SETB 02EH
        POP P_SW2_REG
        POP 083H
        POP 082H
        POP ACC_REG
        POP IE_REG
        ORL IE_REG,#082H
        SETB 08CH
        RET
WALL_CLOCK_OFF:
        POP P_SW2_REG
        POP 083H
        POP 082H
        POP ACC_REG
        POP IE_REG
        CLR 0A9H
        RET

        ORG 03D00H
WALL_SNAPSHOT:
        PUSH IE_REG
        CLR EA_BIT
        PUSH ACC_REG
        PUSH 082H
        PUSH 083H
        MOV DPTR,#07274H
        MOVX A,@DPTR
        MOV 047H,A
        INC DPTR
        MOVX A,@DPTR
        MOV 049H,A
        INC DPTR
        MOVX A,@DPTR
        MOV 048H,A
        POP 083H
        POP 082H
        POP ACC_REG
        POP IE_REG
        RET

        ORG 03D40H
WALL_BASIC_TIME_READ:
        MOV C,EA_BIT
        LCALL 03D00H
        PUSH 047H
        MOV R2,048H
        MOV A,049H
        LJMP 0145AH

        ORG 03D60H
WALL_BASIC_TIME_WRITE:
        MOV C,EA_BIT
        PUSH IE_REG
        CLR EA_BIT
        PUSH ACC_REG
        PUSH 082H
        PUSH 083H
        MOV DPTR,#07274H
        CLR A
        MOVX @DPTR,A
        MOV 047H,A
        INC DPTR
        MOV A,R1
        MOVX @DPTR,A
        MOV 049H,A
        INC DPTR
        MOV A,R3
        MOVX @DPTR,A
        MOV 048H,A
        POP 083H
        POP 082H
        POP ACC_REG
        POP IE_REG
        RET

        ORG 03DA0H
WALL_BASIC_TIME_COMPARE:
        LCALL 03D00H
        MOV A,048H
        MOV R1,049H
        LJMP 0085CH
""".strip("\n").splitlines()
