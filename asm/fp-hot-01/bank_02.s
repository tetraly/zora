.SEGMENT "ZORA_FP_HOT_01_PLAY"

; ZORA FP-HOT-01: the Select hot key's mode, in the saved Items block
; (Items+$23, a slot no item uses; 0 in a new file): 0 = Select cycles
; the B item, nonzero = Select pauses. Its five-tile label is kept as a
; transfer record in WRAM (docs/rom-map.md), which the item screen's
; heading pointer names (TransferBufAddrs).
HotKeyMode := Items+$23
HotKeyLabelRecord := $6C7F
HOT_KEY_LABEL_RECORD_SIZE = 9       ; address, count, 5 tiles, terminator

SELECT_BUTTON = $20
CYCLE_FORWARD = $01
NO_SLOT = $0F
SLOT_FOR_NO_SLOT = $07

; fp-aitem-01's AItemSlot (docs/rom-map.md): 0 = the sword on A, $80 + slot =
; that B item on A. Select skips the item on A, so A and B never hold the same.
AItemSlot := $652D
ITEM_ON_A = $80

HotKeyLabelRecords:
    ; Mode 0: ITEMS. Mode nonzero: PAUSE. ZORA's own labels.
    .BYTE $29, $84, $05, $12, $1D, $0E, $16, $1C, $FF
    .BYTE $29, $84, $05, $19, $0A, $1E, $1C, $0E, $FF

; Every play frame, at the Select check: keep the label record current,
; and in the cycling mode select the next occupied B slot but the item on
; A. Returns Z set (no pause) unless Select was pressed in the pausing mode.
HotKeyFrame:
    LDY #$00
    LDA HotKeyMode
    BEQ :+
    LDY #HOT_KEY_LABEL_RECORD_SIZE
:
    LDX #$00
@CopyLabel:
    LDA HotKeyLabelRecords, Y
    STA HotKeyLabelRecord, X
    INY
    INX
    CPX #HOT_KEY_LABEL_RECORD_SIZE
    BNE @CopyLabel

    LDA ButtonsPressed
    AND #SELECT_BUTTON
    BEQ @Return                 ; No Select: Z set.
    LDA HotKeyMode
    BNE @Pause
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
    RTS

@Pause:
    LDA #SELECT_BUTTON          ; Z clear: PRG0's pause toggle.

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
