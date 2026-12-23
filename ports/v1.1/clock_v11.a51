; Native 8-bit Ai8051U wall clock; attach to the pinned V1.1 safety image.
; XRAM 7272, 7274..7277 is above BASIC end 6F00, outside the existing
; 7108..712F / 7208..722F IRAM mirrors, 72FC mailbox, and 7400+ USB data.
ACC_REG EQU 0E0H
PSW_REG EQU 0D0H
DPS_REG EQU 0E3H
IE_REG EQU 0A8H
EA_BIT EQU 0AFH
ET0_BIT EQU 0A9H
TR0_BIT EQU 08CH
TF0_BIT EQU 08DH
P_SW2_REG EQU 0BAH

        ORG 03400H
WALL_T0:
        PUSH ACC_REG
        PUSH PSW_REG
        PUSH DPS_REG
        MOV DPS_REG,#00H
        PUSH 082H
        PUSH 083H
        CLR TF0_BIT
        MOV DPTR,#07274H
        MOVX A,@DPTR
        INC A
        CJNE A,#0C8H,T0_FRACTION
        CLR A
        MOVX @DPTR,A
        INC DPTR
        MOVX A,@DPTR
        INC A
        MOVX @DPTR,A
        JNZ T0_DONE
        INC DPTR
        MOVX A,@DPTR
        INC A
        MOVX @DPTR,A
        SJMP T0_DONE
T0_FRACTION:
        MOVX @DPTR,A
T0_DONE:
        POP 083H
        POP 082H
        POP DPS_REG
        POP PSW_REG
        POP ACC_REG
        RETI

        ORG 03460H
CLOCK_CONTROL:
        PUSH IE_REG
        CLR EA_BIT
        PUSH ACC_REG
        PUSH 082H
        PUSH 083H
        PUSH P_SW2_REG
        CLR ET0_BIT
        CLR TR0_BIT
        CLR TF0_BIT
        CLR 02EH
        MOV DPTR,#07277H
        CLR A
        MOVX @DPTR,A
        JNC CLOCK_OFF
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
        CJNE A,#02H,CLOCK_40M
        MOV 08AH,#073H
        MOV 08CH,#0DFH
        SJMP CLOCK_START
CLOCK_40M:
        MOV 08AH,#0E5H
        MOV 08CH,#0BEH
CLOCK_START:
        SETB 02EH
        POP P_SW2_REG
        POP 083H
        POP 082H
        POP ACC_REG
        POP IE_REG
        ORL IE_REG,#082H
        SETB TR0_BIT
        RET
CLOCK_OFF:
        POP P_SW2_REG
        POP 083H
        POP 082H
        POP ACC_REG
        POP IE_REG
        CLR ET0_BIT
        RET

        ORG 03500H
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

        ORG 03540H
WALL_TIME_READ:
        LCALL WALL_SNAPSHOT
        PUSH 047H
        MOV R2,048H
        MOV A,049H
        LJMP 0172CH

        ORG 03560H
WALL_TIME_WRITE:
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

        ORG 035A0H
WALL_TIME_COMPARE:
        LCALL WALL_SNAPSHOT
        MOV A,048H
        MOV R1,049H
        LJMP 007EDH

        ORG 035C0H
WALL_INIT:
        CLR ET0_BIT
        CLR TR0_BIT
        CLR TF0_BIT
        MOV DPS_REG,#00H
        PUSH P_SW2_REG
        ORL P_SW2_REG,#080H
        MOV DPTR,#0FE01H
        MOVX A,@DPTR
        POP P_SW2_REG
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
        LJMP 00387H

; All three call sites preserve their original SDK target and do not alter its
; image. The shared active-state test restores ACC/DPTR and only enables ET0
; when CLOCK is running. The native Timer0 ISR uses no swapped BASIC IRAM.
        ORG 03600H
SDK_PUT_WITH_T0:
        LCALL BRIDGE_T0
        LJMP 0833CH
        ORG 03610H
SDK_GET_WITH_T0:
        LCALL BRIDGE_T0
        LJMP 08314H
        ORG 03620H
SDK_READY_WITH_T0:
        LCALL BRIDGE_T0
        LJMP 082ECH
        ORG 03630H
BRIDGE_T0:
        PUSH ACC_REG
        PUSH 082H
        PUSH 083H
        MOV DPTR,#07277H
        MOVX A,@DPTR
        JZ BRIDGE_CLOCK_OFF
        SETB ET0_BIT
BRIDGE_CLOCK_OFF:
        POP 083H
        POP 082H
        POP ACC_REG
        SETB EA_BIT
        RET

; BASIC V1.1 uses the same six-byte positive BCD constant format: use the
; active SDK's nominal oscillator on startup, but not the mutable XTAL value
; to set the MCU's physical timer rate. Restore A/PSW like the original MOV.
        ORG 03660H
XTAL_DEFAULT:
        PUSH ACC_REG
        PUSH PSW_REG
        MOV DPTR,#07272H
        MOVX A,@DPTR
        CJNE A,#02H,XTAL_40M
        MOV DPTR,#03686H
        SJMP XTAL_DONE
XTAL_40M:
        MOV DPTR,#03680H
XTAL_DONE:
        POP PSW_REG
        POP ACC_REG
        RET
        ORG 03680H
        DB 088H,00H,00H,00H,00H,040H
        DB 088H,00H,00H,00H,00H,020H
        END
