; ZORA FP-AITEM-01's item-screen modes: the calls that must run with bank 5 in.
; Every decision is bank 6's (AModeBefore and AModeAfter, in bank_06.s). Two
; segments: bank 5's $BEF7-$BEFF holds 9 free bytes before Mirror Overworld's
; site at $BF00, so AModeMenu takes Compass Chime's freed $BDB2-$BDBF.

AMode := $0378                  ; not saved; ClearRam zeroes it at power-on and reset
A_MODE_BEFORE = $03             ; AItemDispatch's X for AModeBefore
A_ITEM_MENU_AFTER = AItemMenuHook+3     ; its LDX #$01 / BNE AItemCallBank6: AItemMenu and the boxes

.SEGMENT "ZORA_FP_AITEM_01_MENU"

; UpdateMenuActive calls this in place of UpdateSubmenuSelection.
AModeMenu:
    LDX #A_MODE_BEFORE
    JSR AItemCallBank6          ; X = 1: run the game's cursor
    DEX
    BNE :+
    JSR UpdateSubmenuSelection
:
    JMP A_ITEM_MENU_AFTER

.SEGMENT "ZORA_FP_AITEM_01_OPEN"

; Every opening of the item screen starts in B mode (UpdateMenuCommon1's first call).
AModeOpen:
    LDA #$00
    STA AMode
    JMP HideAllSprites
