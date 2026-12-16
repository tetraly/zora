.SEGMENT "ZORA_F2_FAR_CALL"

; The far side of FarCall (the fixed bank's shared far-call stub, patch.toml). FarCall maps this bank and
; jumps here with the routine's number in A.
;
; A far routine:
; - is listed in FarCallRoutines, at the number its callers load into A;
; - gets X and Y as the caller left them, and A undefined;
; - ends with LDA #home bank / JMP SwitchBank, which maps its caller's bank again and returns to the
;   caller (SwitchBank leaves A = 0 and the carry clear, so it hands back results in X, Y or RAM);
; - does not call FarCall itself (FarCallSavedX holds one call's X).
FAR_CALL_SLOTS = 16
FarCallSavedX := $0377                  ; not saved; no label or literal in the disassembly names $0360-$037F

; Params:
; A: the routine's number
; X, Y: the routine's
FarDispatch:
    STX FarCallSavedX
    ASL
    TAX
    LDA FarCallRoutines+1, X
    PHA
    LDA FarCallRoutines, X
    PHA
    LDX FarCallSavedX
    RTS                                 ; to the routine: the table holds each address minus one

; One .ADDR Routine - 1 per far routine, by number. Empty slots are $FFFF.
FarCallRoutines:
    .RES FAR_CALL_SLOTS * 2, $FF
