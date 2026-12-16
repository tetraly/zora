.SEGMENT "ZORA_FP_HOT_01_PLAY"

; ZORA FP-HOT-01, swap-only choice (a player setting, FP-SET-01): the
; toggle choice held in its item-cycling mode, without the mode, its label
; or the item-screen toggle. Select never pauses, and nothing is saved.

SELECT_BUTTON = $20
CYCLE_FORWARD = $01
NO_SLOT = $0F
SLOT_FOR_NO_SLOT = $07

; fp-aitem-01's AItemSlot (docs/rom-map.md): 0 = the sword on A, $80 + slot =
; that B item on A. Select skips the item on A, so A and B never hold the same.
AItemSlot := $652D
ITEM_ON_A = $80

; Every play frame, at the Select check: on a new Select press, select the
; next occupied B slot but the item on A. Always returns Z set: PRG0's pause toggle never runs.
HotKeyFrame:
    LDA ButtonsPressed
    AND #SELECT_BUTTON
    BEQ @Return                 ; No Select: Z set.
    LDY SelectedItemSlot
    JSR SelectNextBSlot
    LDA SelectedItemSlot
    ORA #ITEM_ON_A
    CMP AItemSlot
    BNE @NoPause
    LDY SelectedItemSlot        ; B reached A's item: search once more from
    JSR SelectNextBSlot         ; it (back to B's own slot if nothing else).
@NoPause:
    LDA #$00                    ; Z set: no pause.

@Return:
    RTS

; Select the next occupied B slot after slot Y (the letter's $0F counts as
; the potion's slot), in bank 5's FindAndSelectOccupiedItemSlot.
SelectNextBSlot:
    CPY #NO_SLOT
    BNE :+
    LDY #SLOT_FOR_NO_SLOT
:
    LDA #CYCLE_FORWARD
    JMP FindItemSlotInBank5
