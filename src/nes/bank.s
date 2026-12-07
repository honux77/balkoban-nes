; balkoban-nes - MMC3 PRG bank switching
;
; Windows: $8000 = R6 (code of the current screen module), $A000 = R7 (data).
; Data banks are the odd BANKnn segments in cfg/mmc3.cfg (linked at $A000).
;
; NMI safety: the NMI (music, later) maps its own bank at $A000 and then
; restores _bank_a000 and the bank-select register from _mmc3_sel. So main
; code must always write the shadow first, then the hardware, as below.

.import popa, popax
.importzp ptr1, ptr2, ptr3, tmp1
.export _bank_a000, _bank_8000, _mmc3_sel
.export _bank_set_a000, _bank_set_8000, _bank_copy

MMC3_SELECT = $8000
MMC3_DATA   = $8001

.segment "BSS"
_bank_a000: .res 1      ; bank main code has mapped at $A000
_bank_8000: .res 1      ; code bank mapped at $8000 (screen modules)
_mmc3_sel:  .res 1      ; last value main code wrote to $8000

.code

; void bank_set_a000(u8 bank)
_bank_set_a000:
    sta _bank_a000
    ldx #7
    stx _mmc3_sel
    stx MMC3_SELECT
    sta MMC3_DATA
    rts

; void bank_set_8000(u8 bank) - code bank; never call it from code in $8000
_bank_set_8000:
    sta _bank_8000
    ldx #6
    stx _mmc3_sel
    stx MMC3_SELECT
    sta MMC3_DATA
    rts

; void bank_copy(u8 bank, const u8* src, u8* dst, u16 n)
; Copy n bytes from src (an address in $A000-$BFFF of bank) to RAM.
; The previous $A000 bank is restored afterwards.
_bank_copy:
    sta ptr1
    stx ptr1+1          ; n
    jsr popax
    sta ptr3
    stx ptr3+1          ; dst
    jsr popax
    sta ptr2
    stx ptr2+1          ; src
    jsr popa            ; bank
    ldx _bank_a000
    stx tmp1            ; previous bank
    jsr _bank_set_a000

    ldy #0
    ldx ptr1+1          ; whole pages
    beq @rest
@page:
    lda (ptr2),y
    sta (ptr3),y
    iny
    bne @page
    inc ptr2+1
    inc ptr3+1
    dex
    bne @page
@rest:
    ldx ptr1
    beq @done
@byte:
    lda (ptr2),y
    sta (ptr3),y
    iny
    dex
    bne @byte
@done:
    lda tmp1
    jmp _bank_set_a000
