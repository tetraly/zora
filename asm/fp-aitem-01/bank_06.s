.SEGMENT "ZORA_FP_AITEM_01"

; ZORA FP-AITEM-01: put a B-button item on the A button instead of the sword.
;
; The item screen has two modes (segment ZORA_FP_AITEM_01_MODE, below). B mode
; is the original game's; A switches to A mode, where left/right choose A's
; item. Both status bar boxes are drawn in the item screen, so the player sees
; what A and B hold.
;
; AItemSlot is in cartridge RAM that the game never uses (docs/rom-map.md).
; It is not part of a save file: it survives a reset, is shared by the three
; files, and holds garbage on a new cartridge, so every entry checks it.
;   0         the sword is on A (vanilla)
;   $80|slot  an item is on A; slot is a SelectedItemSlot value
;             (0 = boomerang pseudo-slot, 1-8 but 3, $0F = letter)
;
; If the item on A runs out (bombs, food, potions), A goes back to the sword.

AItemSlot := $652D

STATUS_BAR_Y = $1F
SUBMENU_STATUS_BAR_Y = STATUS_BAR_Y + $B0  ; The status bar is $B0 lower in the item screen.
A_BOX_X = $94
B_BOX_X = $7C

; X: 0 = draw the A box, 1 = the item screen, 2 = the A and B buttons,
; 3 = the item screen before its cursor (AModeBefore, below).
AItemDispatch:
    JSR ValidateAItemSlot
    CPX #$01
    BEQ AItemMenu
    BCC :+
    JMP AModeDispatch
:
    LDA #STATUS_BAR_Y
    JMP DrawAItemAtY

; Puts the sword on A if AItemSlot isn't a value this code writes. Keeps X.
ValidateAItemSlot:
    LDA AItemSlot
    BEQ @Exit
    BPL @Bad
    EOR #$80                    ; Bit 7 is set here, so this clears it.
    CMP #$0F
    BEQ @Exit
    CMP #$09
    BCS @Bad
    CMP #$03                    ; The bow's slot can't be selected.
    BNE @Exit
@Bad:
    LDA #$00
    STA AItemSlot
@Exit:
    RTS

; The item screen, after its cursor: the two modes (AModeAfter, in the
; segment ZORA_FP_AITEM_01_MODE), then draw both boxes. The 29 bytes after the
; JMP are what the first version's A toggle took, so every address after them,
; AItemInput's included (Red Bubble Curse's SWORD_BLOCK_TEST), stays.
AItemMenu:
    JMP AModeAfter
    .RES 29, $EA

AItemDrawBoxes:
    LDX SelectedItemSlot
    BNE @DrawB
    LDX #$1E                    ; Boomerang pseudo-slot: magic, else wooden.
    LDA Items, X
    BNE @DrawB
    DEX
@DrawB:
    LDA Items, X
    BEQ :+                      ; Nothing to draw (no items at all).
    LDA #SUBMENU_STATUS_BAR_Y
    STA $01
    LDA #B_BOX_X
    JSR DrawSlotAtX
:
    LDA #SUBMENU_STATUS_BAR_Y
    ; Fall through.

; A: the Y coordinate. Draws the sword or the A item in the A box. Puts the
; sword back on A if the item ran out; follows B's fallback between the
; potion and the letter.
DrawAItemAtY:
    STA $01
    LDA AItemSlot
    BPL @Sword
    AND #$7F
    TAX
    BNE @NotBoomerang

    ; Boomerang pseudo-slot: draw the magic boomerang, else the wooden one.
    LDX #$1E
    LDA Items, X
    BNE @Draw
    DEX
    LDA Items, X
    BNE @Draw
    BEQ @PutSwordBack

@NotBoomerang:
    CPX #$0F
    BNE @CheckItem
    LDA Potion                  ; The letter is on A. If we have a potion,
    BEQ @CheckItem
    LDX #$07                    ; then put the potion on A instead.
    LDA #$87
    STA AItemSlot

@CheckItem:
    LDA Items, X
    BNE @Draw
    CPX #$07                    ; Out of potions? Fall back to the letter.
    BNE @PutSwordBack
    LDA InvLetter
    BEQ @PutSwordBack
    LDX #$0F
    LDA #$8F
    STA AItemSlot
    BNE @Draw

@PutSwordBack:
    LDA #$00
    STA AItemSlot

@Sword:
    LDX #$00
    LDA Items, X
    BNE @Draw
    RTS                         ; There's no sword.

@Draw:
    LDA #A_BOX_X

; A: X coordinate, [01]: Y, X: item slot. DrawItemInInventory is in bank 7,
; and its tables are in RAM, so it works with bank 6 in.
DrawSlotAtX:
    PHA
    TXA
    TAY
    PLA
    STA $00
    JMP DrawItemInInventory

; The A and B buttons, from Link_HandleInput (bank 5). [03]: the buttons
; pressed; ButtonsPressed: Link_FilterInput's mask (it masks every button
; when Link faces out at a room edge, and all but A when he backs into one).
;
; Stores the masked buttons in ButtonsPressed for the B code that follows.
; With the sword on A, exactly as the game did. With an item on A, A gets B's
; bit of the mask, so the A item works wherever B items do.
;
; If A is to do something, makes the trampoline return into that routine
; (WieldSword or the A item's routine), which then returns to
; Link_HandleInput.
AItemInput:
    LDA AItemSlot
    BMI @Item

    ; The sword is on A.
    LDA $03
    AND ButtonsPressed
    STA ButtonsPressed
    BPL @Exit                   ; If A wasn't pressed, return.
    LDA SwordBlockedLongTimer
    ORA SwordBlocked
    BNE @Exit                   ; If the sword is blocked, return.
    LDA #>(WieldSword-1)
    LDY #<(WieldSword-1)
    JMP ReturnIntoRoutine

@Item:
    LDA $03                     ; Move A's bit to B's place,
    AND #$80
    LSR
    AND ButtonsPressed          ; keep it if B's bit of the mask is set,
    ASL                         ; and move it back.
    STA $02
    LDA $03
    AND ButtonsPressed
    AND #$7F
    ORA $02
    STA ButtonsPressed
    BPL @Exit                   ; If A wasn't pressed (or is masked), return.
    LDA AItemSlot
    AND #$7F
    CMP #$0F
    BEQ @Exit                   ; The letter does nothing, as in WieldItem.
    ASL
    TAX
    LDY WieldRoutinesMinus1, X
    LDA WieldRoutinesMinus1+1, X
    JMP ReturnIntoRoutine

@Exit:
    RTS

; A: high byte, Y: low byte of a routine's address - 1. Puts it on the stack
; under the return into AItemCallBank6, so that AItemCallBank6's last RTS
; (in SwitchBank, with bank 5 in) goes into the routine. Reached by JMP, so
; the top of the stack is the return into AItemCallBank6.
ReturnIntoRoutine:
    TAX
    PLA
    STA $00
    PLA
    STA $01
    TXA
    PHA
    TYA
    PHA
    LDA $01
    PHA
    LDA $00
    PHA
    RTS

; WieldItem_JumpTable's routines, minus 1 for RTS (indexed by slot 0-8).
; Pegasus Boots rewrites WieldBoomerang in place, so its entry stays right.
WieldRoutinesMinus1:
    .ADDR WieldBoomerang-1
    .ADDR WieldBomb-1
    .ADDR WieldArrow-1
    .ADDR WieldNothing-1
    .ADDR WieldCandle-1
    .ADDR WieldFlute-1
    .ADDR WieldFood-1
    .ADDR WieldPotion-1
    .ADDR WieldRod-1

.SEGMENT "ZORA_FP_AITEM_01_MODE"

; The item screen's two modes (2026-11-29).
;
; B mode is the original game's: left/right choose B's item, and nothing is
; skipped. If B's cursor lands on A's item, A goes back to the sword, so no
; item is on both buttons.
;
; A (not with Up held: the death warp's press) switches to A mode. The line
; reads USE A BUTTON FOR THIS, the small box and the cursor show A's item,
; and left/right choose A's item: they skip B's item and the letter, and stop
; at the sword where the items wrap around (no stop when Link has no sword;
; there the small box shows the sword and the cursor is hidden). A or B goes
; back to B mode. Start closes the screen as usual, and every opening starts
; in B mode (AModeOpen, bank 5).
;
; Each frame bank 5's AModeMenu calls AModeBefore (X = 3), runs the game's
; UpdateSubmenuSelection if asked, then AItemMenu (X = 1), which comes here
; to AModeAfter. In A mode, A moves itself (AModeNext) and lends its slot to
; SelectedItemSlot, with AM_SearchDir equal to the input, so the game's routine
; only draws the small box and the cursor; AModeAfter gives B its slot back.

AMode := $0378                  ; not saved; ClearRam zeroes it at power-on and reset
AMODE_A = $80                   ; A mode
AMODE_TILE = $40                ; the line's button tile still has to be written
AMODE_B_SLOT = $0F              ; A mode: B's slot (0-8, or $0F for the letter)

AM_SearchDir := $EF                ; UpdateSubmenuSelection's last input direction
AM_LETTER_SLOT = $0F
AM_POTION_SLOT = $07
AM_BOW_PLACE = $03                 ; the bow's place in the cycle: never chosen
AM_CYCLE_PLACES = $09              ; slots 0-8, as Cycle9InDirection counts them
AM_LAST_PLACE = $08
AM_FIRST_UP_OR_DOWN = $04
AM_UP_BUTTON = $08
AM_A_BUTTON = $80
AM_A_OR_B_BUTTON = $C0
AM_SELECTION_TUNE = $01
AM_OFF_SCREEN_Y = $F8
AM_CURSOR_LEFT_Y = Sprites+28      ; UpdateSubmenuSelection's two cursor sprites
AM_CURSOR_RIGHT_Y = Sprites+32
AM_SMALL_BOX_X = $40               ; the small box, as UpdateSubmenuSelection draws it
AM_SMALL_BOX_Y = $36
AM_SWORD_SLOT = $00
AM_A_TILE = $0A                    ; the font's "A" and "B"
AM_B_TILE = $0B
AM_RECORD_END = $FF

AModeDispatch:
    CPX #$03
    BEQ AModeBefore
    JMP AItemInput

; Before the game's cursor. Returns X = 1 to run UpdateSubmenuSelection, else 0.
AModeBefore:
    BIT AMode
    BMI @AMode
    LDX #$01                    ; B mode: the game's own cursor
    RTS
@AMode:
    LDA AMode
    AND #<~AMODE_B_SLOT
    ORA SelectedItemSlot        ; keep B's slot
    STA AMode
    JSR AModePressed
    LDA ObjInputDir             ; the game's routine then sees no new input
    STA AM_SearchDir
    BCC :+
    JSR AModeNext
:
    LDX #$00
    LDA AItemSlot
    BEQ @Exit                   ; the sword stop: nothing for the game's routine to draw
    AND #$7F
    STA SelectedItemSlot        ; lend A's slot to the game's cursor
    INX
@Exit:
    RTS

; C set if left or right is newly pressed: UpdateSubmenuSelection's own test
; (a new input direction below up and down).
AModePressed:
    LDA ObjInputDir
    CMP AM_SearchDir
    BEQ @No
    CMP #AM_FIRST_UP_OR_DOWN
    BCS @No
    CMP #$01                    ; C clear only for no direction
    RTS
@No:
    CLC
    RTS

; A's next choice in AM_SearchDir's direction: the next slot A may take, or the
; sword stop where the cycle wraps. Nothing else to take: A keeps its choice.
AModeNext:
    LDA AItemSlot
    BEQ @FromStop
    AND #$7F
    CMP #AM_LETTER_SLOT
    BNE :+
    LDA #AM_POTION_SLOT            ; the letter shares the potion's place
:
    TAY
    BPL @Start                  ; (always)
@FromStop:
    LDY #$FF                    ; forward: the next place is slot 0
    LDA AM_SearchDir
    LSR
    BCS @Start
    LDY #AM_CYCLE_PLACES           ; backward: the next place is slot 8
@Start:
    LDX #AM_CYCLE_PLACES
@Loop:
    JSR AModeCycle
    BCC @Check
    LDA Items+AM_SWORD_SLOT
    BNE @Stop                   ; the cycle wrapped: the sword stop
@Check:
    JSR AModeChoosable
    BNE @Take
    DEX
    BNE @Loop
    RTS
@Stop:
    LDA #$00
    BEQ @Store                  ; (always)
@Take:
    TYA
    ORA #$80
@Store:
    CMP AItemSlot
    BEQ @Same
    STA AItemSlot
    LDA #AM_SELECTION_TUNE
    STA Tune1Request
@Same:
    RTS

; Y: the next place in AM_SearchDir's direction (bit 0: forward, as
; Cycle9InDirection reads it). C set if the cycle wrapped.
AModeCycle:
    LDA AM_SearchDir
    LSR
    BCC @Back
    INY
    CPY #AM_CYCLE_PLACES
    BCC @Done
    LDY #$00
    RTS
@Back:
    DEY
    CPY #$FF
    BCC @Done
    LDY #AM_LAST_PLACE
@Done:
    RTS

; Z clear if A may take slot Y: an item Link has, as the game's cursor counts
; them, but not the bow's place, B's slot or the letter.
AModeChoosable:
    CPY #AM_BOW_PLACE
    BEQ @No
    TYA
    EOR AMode
    AND #AMODE_B_SLOT
    BEQ @No                     ; B's slot (on the letter there is no potion, so slot 7 fails below)
    TYA
    BNE @NotBoomerang
    LDA InvBoomerang
    ORA InvMagicBoomerang
    RTS
@NotBoomerang:
    LDA Items, Y                ; slot 7 is the potion's, so the letter is never taken
    BEQ @Exit
    CPY #$02
    BNE @Exit                   ; Z clear here
    LDA Bow                     ; arrows need the bow
@Exit:
    RTS
@No:
    LDA #$00
    RTS

; After the game's cursor (from AItemMenu): B's slot back, the buttons, the
; line's tile, then both status bar boxes.
AModeAfter:
    BIT AMode
    BPL @BMode
    LDA AMode
    AND #AMODE_B_SLOT
    STA SelectedItemSlot        ; B gets its slot back
    LDA AItemSlot
    BNE :+
    JSR AModeDrawStop           ; this frame A stood at the sword stop
:
    JSR AModeButtons
    BEQ @Tile
    LDA #AMODE_TILE             ; A or B: back to B mode
    BNE @Switch                 ; (always)
@BMode:
    LDA SelectedItemSlot
    ORA #$80
    CMP AItemSlot
    BNE :+
    LDA #$00                    ; B landed on A's item: A goes back to the sword
    STA AItemSlot
:
    JSR AModeButtons
    AND #AM_A_BUTTON
    BEQ @Tile
    LDA #AMODE_A | AMODE_TILE   ; A: A mode
@Switch:
    STA AMode
    LDA #AM_SELECTION_TUNE
    STA Tune1Request
@Tile:
    JSR AModeTile
    JMP AItemDrawBoxes

; A: the A and B presses this frame, none while Up is held (the death warp's
; press, Up + A, with the player setting that reads controller 1). Z set if none.
AModeButtons:
    LDA ButtonsDown
    AND #AM_UP_BUTTON
    BNE @None
    LDA ButtonsPressed
    AND #AM_A_OR_B_BUTTON
    RTS
@None:
    LDA #$00
    RTS

; The sword stop: the cursor's sprites off screen and the sword in the small box.
AModeDrawStop:
    LDA #AM_OFF_SCREEN_Y
    STA AM_CURSOR_LEFT_Y
    STA AM_CURSOR_RIGHT_Y
    LDX #AM_SWORD_SLOT
    LDA Items, X
    BEQ @Exit                   ; no sword: the box stays empty
    LDA #AM_SMALL_BOX_Y
    STA $01
    LDA #AM_SMALL_BOX_X
    JMP DrawSlotAtX
@Exit:
    RTS

; The line's "B" (nametable 2 $2A46, in USE B BUTTON) becomes "A" in A mode and
; back. It goes through DynTileBuf when nothing else has claimed this frame's
; transfer (fp-hot-01's Select label, the rupee counter, Show Item Pickups);
; otherwise it waits for the next frame.
AModeTile:
    BIT AMode
    BVC @Exit
    LDA TileBufSelector
    BNE @Exit
    LDA DynTileBuf
    BPL @Exit
    LDX #$03
:
    LDA AModeTileRecord, X
    STA DynTileBuf, X
    DEX
    BPL :-
    LDA #AM_RECORD_END
    STA DynTileBuf+4
    BIT AMode
    BMI :+
    LDA #AM_B_TILE
    STA DynTileBuf+3
:
    LDA AMode
    AND #<~AMODE_TILE
    STA AMode
@Exit:
    RTS

AModeTileRecord:
    .BYTE $2A, $46, $01, AM_A_TILE
