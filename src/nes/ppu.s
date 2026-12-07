; balkoban-nes - direct VRAM access (rendering must be off, see ppu_off)
;
; cc65 fastcall: the last argument is in A/X, the others on the C stack.

.import popa, popax
.importzp ptr1, ptr2, tmp1
.export _vram_addr, _vram_fill, _vram_write

PPUSTATUS = $2002
PPUADDR   = $2006
PPUDATA   = $2007

; void vram_addr(u16 addr)
_vram_addr:
    bit PPUSTATUS       ; reset the address latch
    stx PPUADDR
    sta PPUADDR
    rts

; void vram_fill(u16 addr, u8 val, u16 n)
_vram_fill:
    sta ptr1
    stx ptr1+1          ; n
    jsr popa
    sta tmp1            ; val
    jsr popax
    jsr _vram_addr
    lda tmp1
    ldx ptr1+1          ; whole pages
    beq @rest
    ldy #0
@page:
    sta PPUDATA
    iny
    bne @page
    dex
    bne @page
@rest:
    ldy ptr1            ; remaining bytes
    beq @done
@byte:
    sta PPUDATA
    dey
    bne @byte
@done:
    rts

; void vram_write(u16 addr, const u8* src, u16 n)
_vram_write:
    sta ptr1
    stx ptr1+1          ; n
    jsr popax
    sta ptr2
    stx ptr2+1          ; src
    jsr popax
    jsr _vram_addr
    ldy #0
    ldx ptr1+1
    beq @rest
@page:
    lda (ptr2),y
    sta PPUDATA
    iny
    bne @page
    inc ptr2+1
    dex
    bne @page
@rest:
    ldx ptr1
    beq @done
@byte:
    lda (ptr2),y
    sta PPUDATA
    iny
    dex
    bne @byte
@done:
    rts
