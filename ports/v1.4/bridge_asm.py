"""Assembler text for the native full-IRAM USB/BASIC boundary; independent of board access."""
PUT=0x3800
GET=0x3900
READY=0x3A00
START=0x3B00
CLOCK_CONTROL=0x3B80
CLOCK_DIV=0x7272

C_IMAGE=0x7000
BASIC_IMAGE=0x7100
BASIC_SP=0x7270
C_PSW2=0x7271
IO_BYTE=0x72FC
DPTR_SHADOW=0x7360

def emit(wall=False):
    if wall:
        import wall_clock
    lines=[]
    def add(*items): lines.extend(items)
    def data(i): return f"0{i:04X}H"
    def save(base,name):
        add(f"    MOV DPTR,#{data(base)}",
            "    MOV A,00H",
            "    MOVX @DPTR,A",
            "    INC DPTR",
            "    MOV R0,#01H",
            name+":",
            "    MOV A,@R0",
            "    MOVX @DPTR,A",
            "    INC DPTR",
            "    INC R0",
            f"    CJNE R0,#00H,{name}")
    def load(base,name):
        add(f"    MOV DPTR,#{data(base+1)}",
            "    MOV R0,#01H",
            name+":",
            "    MOVX A,@DPTR",
            "    MOV @R0,A",
            "    INC DPTR",
            "    INC R0",
            f"    CJNE R0,#00H,{name}",
            f"    MOV DPTR,#{data(base)}",
            "    MOVX A,@DPTR",
            "    MOV R0,A")
    add("; All instructions are standard MCS-51; native 8-bit mode, never a host emulator.",
        "; 0AFH direct = IE2/EUSB; 0AFH bit = IE.EA. P_SW2 is direct 0BAH.",
        "; The SDK ISR executes only when complete SDK IRAM is installed.",
        "; No LCALL frames remain live across IRAM replacement; no dynamic stack alias.",
        "; Preserve full BASIC IRAM while SDK uses its separate stack. Reserve XRAM 7000..73FF.",
        "; Original SDK code and HID descriptors are copied byte for byte.",
        "SP_REG EQU 081H","ACC_REG EQU 0E0H","B_REG EQU 0F0H",
        "PSW_REG EQU 0D0H","IE_REG EQU 0A8H","IE2_REG EQU 0AFH",
        "EA_BIT EQU 0AFH","DPS_REG EQU 0E3H","P_SW2_REG EQU 0BAH")
    for addr,name,sdk in ((PUT,"PUT",0x833c),(GET,"GET",0x8314),(READY,"READY",0x82ec)):
        add(f"    ORG {data(addr)}",name+"_HOOK:",
            "    PUSH IE_REG",
            "    CLR EA_BIT",
            "    PUSH ACC_REG",
            "    PUSH PSW_REG",
            "    MOV A,SP_REG",
            f"    CJNE A,#0F1H,{name}_STACK_COMPARE",
            name+"_STACK_COMPARE:",
            f"    JC {name}_STACK_OK",
            "    LJMP 035C0H",
            name+"_STACK_OK:",
            "    PUSH B_REG",
            "    PUSH 082H",
            "    PUSH 083H",
            "    PUSH P_SW2_REG",
            "    ANL IE2_REG,#07FH",
            "    ANL P_SW2_REG,#07FH",
            "    MOV DPS_REG,#00H")
        if name=="PUT":
            add("    MOV A,R5",f"    MOV DPTR,#{data(IO_BYTE)}","    MOVX @DPTR,A")
        add(f"    MOV DPTR,#{data(BASIC_SP)}","    MOV A,SP_REG","    MOVX @DPTR,A",
            "    MOV PSW_REG,#00H")
        save(BASIC_IMAGE,name+"_SAVE_BASIC")
        load(C_IMAGE,name+"_LOAD_SDK")
        add("    MOV SP_REG,#080H",
            f"    MOV DPTR,#{data(C_PSW2)}",
            "    MOVX A,@DPTR",
            "    MOV P_SW2_REG,A",
            "    MOV DPS_REG,#00H",
            "    MOV IE_REG,#00H")
        if wall:
            add("    MOV DPTR,#07277H","    MOVX A,@DPTR",f"    JZ {name}_SDK_CLOCK_DISABLED",
                "    SETB 0A9H",f"{name}_SDK_CLOCK_DISABLED:")
        add("    ORL IE2_REG,#080H",
            "    SETB EA_BIT",
            f"    LCALL {data(sdk)}",
            "    CLR EA_BIT",
            "    ANL IE2_REG,#07FH",
            "    MOV DPS_REG,#00H",
            f"    MOV DPTR,#{data(C_PSW2)}",
            "    MOV A,P_SW2_REG",
            "    MOVX @DPTR,A",
            "    ANL P_SW2_REG,#07FH",
            "    MOV PSW_REG,#00H")
        save(C_IMAGE,name+"_SAVE_SDK")
        load(BASIC_IMAGE,name+"_LOAD_BASIC")
        add(f"    MOV DPTR,#{data(BASIC_SP)}",
            "    MOVX A,@DPTR",
            "    MOV SP_REG,A")
        if name in ("GET","READY"):
            # Frame from entry SP: +1 IE, +2 ACC, +3 PSW, +4 B, +5 DPL, +6 DPH, +7 P_SW2.
            # Current arithmetic uses bank 0; restore its R0 from the full snapshot.
            add("    MOV R0,SP_REG")
            add(*(["    DEC R0"]*(5 if name=="GET" else 4)))
            add(f"    MOV DPTR,#{data(IO_BYTE)}","    MOVX A,@DPTR")
            if name=="GET":
                add("    ANL A,#07FH","    MOV @R0,A")
            else:
                add("    JZ READY_EMPTY",
                    "    MOV A,@R0","    ORL A,#080H","    SJMP READY_FLAG",
                    "READY_EMPTY:","    MOV A,@R0","    ANL A,#07FH",
                    "READY_FLAG:","    MOV @R0,A")
            add(f"    MOV DPTR,#{data(BASIC_IMAGE)}","    MOVX A,@DPTR","    MOV R0,A")
        add("    POP P_SW2_REG","    POP 083H","    POP 082H","    POP B_REG",
            "    POP PSW_REG","    POP ACC_REG","    POP IE_REG","    RET")
    add(f"    ORG {data(START)}","START_BASIC:",
        "    CLR EA_BIT","    ANL IE2_REG,#07FH","    MOV IE_REG,#00H","    MOV DPS_REG,#00H",
        f"    MOV DPTR,#{data(C_PSW2)}","    MOV A,P_SW2_REG","    MOVX @DPTR,A",
        "    ORL P_SW2_REG,#080H","    MOV DPTR,#0FE01H","    MOVX A,@DPTR",
        "    ANL P_SW2_REG,#07FH",f"    MOV DPTR,#{data(CLOCK_DIV)}","    MOVX @DPTR,A","    MOV PSW_REG,#00H")
    save(C_IMAGE,"START_SAVE_SDK")
    add(f"    MOV DPTR,#{data(DPTR_SHADOW)}","    CLR A","    MOVX @DPTR,A","    INC DPTR","    MOVX @DPTR,A")
    if wall:
        add("    MOV DPTR,#07274H","    MOVX @DPTR,A","    INC DPTR","    MOVX @DPTR,A",
            "    INC DPTR","    MOVX @DPTR,A","    INC DPTR","    MOVX @DPTR,A")
    add("    LJMP 00391H",f"    ORG {data(CLOCK_CONTROL)}","NATIVE_CLOCK_CONTROL:")
    if wall:
        add(f"    LJMP {data(wall_clock.CLOCK_MANAGER)}",*wall_clock.asm())
    else:
        add("    CLR 0A9H","    CLR 08CH","    CLR 08DH","    CLR 02EH","    JNC CLOCK_RET",
            "    ANL 08EH,#07FH","    ANL 089H,#0F0H","    ORL 089H,#01H",
            "    MOV 08CH,04AH","    MOV 08AH,#00H","    SETB 02EH",
            "    ORL IE_REG,#082H","    SETB 08CH","CLOCK_RET:","    RET")
    add("    END")
    return "\n".join(lines)+"\n"
