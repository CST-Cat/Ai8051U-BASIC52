; Ai8051U native Timer0 clock, separate V1.31 variant. ASEM-51 v1.3.
; Keep original HID ABI and release no external interrupts during the context swap.
; Reserved XRAM: CLKDIV 7272; fraction, seconds low/high, active at 7274..7277.
ACC_REG EQU 0E0H
PSW_REG EQU 0D0H
IE_REG  EQU 0A8H
DPS_REG EQU 0E3H
P_SW2   EQU 0BAH
EA_BIT  EQU 0AFH
ET0_BIT EQU 0A9H
TR0_BIT EQU 08CH
TF0_BIT EQU 08DH
C_BIT   EQU 02EH

        ORG 03400H
BOOT_CLOCK:
        ; This follows original SAVE_C; no saved IRAM globals are changed.
        CLR EA_BIT
        CLR ET0_BIT
        CLR TR0_BIT
        CLR TF0_BIT
        PUSH P_SW2
        ORL P_SW2,#080H
        MOV DPTR,#0FE01H
        MOVX A,@DPTR
        POP P_SW2
        MOV DPTR,#07272H
        MOVX @DPTR,A
        MOV DPTR,#07274H
        CLR A
        MOVX @DPTR,A
        INC DPTR
        MOVX @DPTR,A
        INC DPTR
        MOVX @DPTR,A
        INC DPTR
        MOVX @DPTR,A
        LJMP 0038BH

        ORG 03440H
PUT_CLOCK_GATE:
        MOV DPTR,#07277H
        MOVX A,@DPTR
        JZ PUT_NO_T0
        SETB ET0_BIT
PUT_NO_T0:
        SETB EA_BIT
        LCALL 0833CH
        CLR EA_BIT
        LJMP 03156H

        ORG 03460H
GET_CLOCK_GATE:
        MOV DPTR,#07277H
        MOVX A,@DPTR
        JZ GET_NO_T0
        SETB ET0_BIT
GET_NO_T0:
        SETB EA_BIT
        LCALL 08314H
        CLR EA_BIT
        LJMP 03251H

        ORG 03480H
READY_CLOCK_GATE:
        MOV DPTR,#07277H
        MOVX A,@DPTR
        JZ READY_NO_T0
        SETB ET0_BIT
READY_NO_T0:
        SETB EA_BIT
        LCALL 082ECH
        CLR EA_BIT
        LJMP 03351H

        ORG 034A0H
NATIVE_XTAL_DEFAULT:
        PUSH ACC_REG
        PUSH PSW_REG
        MOV DPTR,#07272H
        MOVX A,@DPTR
        CJNE A,#02H,NATIVE_XTAL_40
        MOV DPTR,#034C6H
        SJMP NATIVE_XTAL_END
NATIVE_XTAL_40:
        MOV DPTR,#034C0H
NATIVE_XTAL_END:
        POP PSW_REG
        POP ACC_REG
        RET

        ORG 034C0H
XTAL_40_BCD:
        DB 088H,00H,00H,00H,00H,040H
XTAL_20_BCD:
        DB 088H,00H,00H,00H,00H,020H

        ORG 03C00H
WALL_T0:
        PUSH ACC_REG
        PUSH PSW_REG
        PUSH DPS_REG
        MOV DPS_REG,#00H
        PUSH 082H
        PUSH 083H
        CLR TF0_BIT
        ; CLOCK owns Timer0. An unrelated ET0 enable while CLOCK is off
        ; must not increment the wall clock or run into stock 400Bh.
        MOV DPTR,#07277H
        MOVX A,@DPTR
        JZ WALL_T0_DONE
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

        ORG 03C60H
WALL_CLOCK_CONTROL:
        ; Original evaluator leaves C=1 for CLOCK 1, C=0 for CLOCK 0.
        PUSH IE_REG
        CLR EA_BIT
        PUSH ACC_REG
        PUSH PSW_REG
        PUSH 082H
        PUSH 083H
        PUSH P_SW2
        CLR ET0_BIT
        CLR TR0_BIT
        CLR TF0_BIT
        CLR C_BIT
        MOV DPTR,#07277H
        CLR A
        MOVX @DPTR,A
        JNC WALL_CLOCK_OFF
        INC A
        MOVX @DPTR,A
        ANL 08EH,#07FH     ; AUXR.T0x12=0: 12T clock.
        ANL 089H,#0F0H     ; TMOD low nibble=0 (Ai native 16-bit auto-reload).
        ORL P_SW2,#080H
        MOV DPTR,#0FEA0H   ; TM0PS extended prescaler, do not inherit SDK settings.
        CLR A
        MOVX @DPTR,A
        ANL P_SW2,#07FH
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
        SETB C_BIT
        POP P_SW2
        POP 083H
        POP 082H
        POP PSW_REG
        POP ACC_REG
        POP IE_REG
        ORL IE_REG,#082H
        SETB TR0_BIT
        RET
WALL_CLOCK_OFF:
        POP P_SW2
        POP 083H
        POP 082H
        POP PSW_REG
        POP ACC_REG
        POP IE_REG
        CLR ET0_BIT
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
        LJMP 01735H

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
        LJMP 007E7H

        END
