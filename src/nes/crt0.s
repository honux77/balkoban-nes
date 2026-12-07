; balkoban-nes - startup, MMC3 setup, NMI, IRQ, vectors
;
; Cartridge: MMC3 (mapper 4), 512 KB PRG-ROM, 8 KB CHR-RAM, 8 KB PRG-RAM.
; The cc65 C parameter stack lives at the top of PRG-RAM ($7C00-$7FFF).
;
; PPU access rule: once rendering is on, only the NMI handler touches the
; PPU. C code queues work (palette, the VRAM update buffer _vbuf) and the
; NMI applies it. While rendering is off (ppu_off), C writes VRAM directly
; and the NMI leaves the PPU alone (_ppu_direct = 1).

.import _main, zerobss, copydata, initlib
.import __CSTACK_START__, __CSTACK_SIZE__
.import __WRAM_START__
.import _bank_set_a000
.import snd_update, _snd_init
.export __STARTUP__ : absolute = 1
.export _frame_count, _ppu_ctrl, _ppu_mask, _ppu_direct
.export _pal_buf, _pal_dirty, _vbuf, _vbuf_len
.export _ppu_wait_nmi, _ppu_on, _ppu_off, _irq_split

.include "zeropage.inc"

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
OAMADDR   = $2003
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
OAMDMA    = $4014
APUSTATUS = $4015
APUFRAME  = $4017
DMCFREQ   = $4010

MMC3_SELECT  = $8000
MMC3_DATA    = $8001
MMC3_MIRROR  = $A000
MMC3_PRGRAM  = $A001
IRQ_DELAY      = 18        ; see irq
MMC3_IRQLATCH  = $C000
MMC3_IRQRELOAD = $C001
MMC3_IRQOFF  = $E000
MMC3_IRQON   = $E001

OAM_BUF   = $0200
VBUF_SIZE = 80          ; must match nes.h; ~14 cycles per byte in the NMI

;-----------------------------------------------------------------------------
.segment "HEADER"
; NES 2.0 header
    .byte "NES", $1A
    .byte 32            ; PRG-ROM: 32 x 16 KB = 512 KB
    .byte 0             ; CHR-ROM: none (CHR-RAM)
    .byte $42           ; mapper 4 low nibble, battery-backed PRG-RAM
    .byte $08           ; NES 2.0 signature, mapper 4 high nibble = 0
    .byte $00           ; submapper 0
    .byte $00           ; ROM size MSBs
    .byte $70           ; PRG-NVRAM 64 << 7 = 8 KB (battery), no volatile PRG-RAM
    .byte $07           ; CHR-RAM 64 << 7 = 8 KB volatile
    .byte $00           ; NTSC
    .byte $00, $00, $00

;-----------------------------------------------------------------------------
.segment "BSS"
_frame_count: .res 1    ; incremented by every NMI
_ppu_ctrl:    .res 1    ; PPUCTRL shadow (NMI enable bit set by the startup)
_ppu_mask:    .res 1    ; PPUMASK shadow, applied in the NMI
_ppu_direct:  .res 1    ; 1 = rendering off, C owns the PPU, NMI skips it
_irq_split:   .res 1    ; scanline where the IRQ switches the background to $1000 (0 = off)
_pal_dirty:   .res 1    ; 1 = upload _pal_buf in the next NMI
_pal_buf:     .res 32
_vbuf_len:    .res 1    ; bytes used in _vbuf (written last by C = commit)
_vbuf:        .res VBUF_SIZE   ; packets: addr hi, addr lo, n, n data bytes

;-----------------------------------------------------------------------------
.segment "STARTUP"

reset:
    sei
    cld
    ldx #$40
    stx APUFRAME        ; no APU frame IRQ
    ldx #$FF
    txs
    inx                 ; X = 0
    stx PPUCTRL         ; no NMI
    stx PPUMASK         ; rendering off
    stx DMCFREQ         ; no DMC IRQ
    stx APUSTATUS       ; all sound channels off
    stx MMC3_IRQOFF     ; no mapper IRQ

    bit PPUSTATUS       ; clear the vblank flag, then wait for the first one
@vbl1:
    bit PPUSTATUS
    bpl @vbl1

    ; clear internal RAM (OAM page = $FF: every sprite off screen)
    txa
@clear:
    sta $0000,x
    sta $0100,x
    sta $0300,x
    sta $0400,x
    sta $0500,x
    sta $0600,x
    sta $0700,x
    inx
    bne @clear
    lda #$FF
@oam:
    sta OAM_BUF,x
    inx
    bne @oam

    ; MMC3 bank registers: CHR-RAM identity mapping, PRG banks 0/1
    ldx #0
@mmc3:
    stx MMC3_SELECT     ; mode bits 6,7 = 0: PRG mode 0, CHR A12 not inverted
    lda mmc3_banks,x
    sta MMC3_DATA
    inx
    cpx #8
    bne @mmc3
    lda #0
    sta MMC3_MIRROR     ; vertical mirroring
    lda #$80
    sta MMC3_PRGRAM     ; PRG-RAM enabled, writable

    ; clear PRG-RAM buffers and C stack; the save page below WRAM is kept
    lda #<__WRAM_START__
    sta ptr1
    lda #>__WRAM_START__
    sta ptr1+1
    lda #0
    tay
    ldx #>($8000 - __WRAM_START__)  ; up to $7FFF
@wram:
    sta (ptr1),y
    iny
    bne @wram
    inc ptr1+1
    dex
    bne @wram

@vbl2:                  ; second vblank: the PPU is warmed up after this
    bit PPUSTATUS
    bpl @vbl2

    ; cc65 runtime
    lda #<(__CSTACK_START__ + __CSTACK_SIZE__)
    sta sp
    lda #>(__CSTACK_START__ + __CSTACK_SIZE__)
    sta sp+1
    jsr zerobss
    jsr copydata
    jsr initlib
    lda #1
    jsr _bank_set_a000  ; same bank as mmc3_banks, but through the shadow
    jsr _snd_init       ; before the first NMI (BSS 0 would read as song 0)

    lda #1
    sta _ppu_direct     ; rendering is off: C may write VRAM
    lda #$A0            ; NMI on, 8x16 sprites, background at $0000
    sta _ppu_ctrl
    sta PPUCTRL         ; NMI on
    cli                 ; MMC3 IRQ (screen split), enabled per frame by the NMI

    jsr _main
@hang:
    jmp @hang

mmc3_banks:
    .byte 0, 2, 4, 5, 6, 7  ; R0-R5: CHR 2K,2K,1K,1K,1K,1K (8 KB RAM)
    .byte 0, 1              ; R6, R7: PRG banks at $8000, $A000

;-----------------------------------------------------------------------------
.code

nmi:
    pha
    txa
    pha
    tya
    pha

    lda _ppu_direct
    beq @ppu_ok
    sta MMC3_IRQOFF     ; no split while the screen is off
    jmp @done           ; C is writing VRAM: don't touch the PPU
@ppu_ok:

    lda #0
    sta OAMADDR
    lda #>OAM_BUF
    sta OAMDMA

    lda _pal_dirty
    bne @pal_upload
    ; VRAM update buffer (skipped on palette frames to stay inside vblank)
    bit PPUSTATUS       ; reset the address latch
    ldx #0
@vbuf:
    cpx _vbuf_len
    bcs @vbuf_done
    lda _vbuf,x
    sta PPUADDR
    lda _vbuf+1,x
    sta PPUADDR
    ldy _vbuf+2,x
    inx
    inx
    inx
@vbuf_byte:
    lda _vbuf,x
    sta PPUDATA
    inx
    dey
    bne @vbuf_byte
    jmp @vbuf
@vbuf_done:
    lda #0
    sta _vbuf_len
    jmp @nopal

@pal_upload:
    ; $3F10/14/18/1C mirror $3F00/04/08/0C: copy them so the last write
    ; (the sprite half) doesn't overwrite the backdrop colour
    lda _pal_buf+0
    sta _pal_buf+16
    lda _pal_buf+4
    sta _pal_buf+20
    lda _pal_buf+8
    sta _pal_buf+24
    lda _pal_buf+12
    sta _pal_buf+28
    bit PPUSTATUS
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #0
@pal:
    lda _pal_buf,x
    sta PPUDATA
    inx
    cpx #32
    bne @pal
    lda #0
    sta _pal_dirty
@nopal:

    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    lda _ppu_ctrl
    sta PPUCTRL
    lda _ppu_mask
    sta PPUMASK

    ; screen split: the MMC3 counts scanlines (PPU A12 rises: background at
    ; $0000, sprites at $1000). Latch N fires at the end of line N - 1; we
    ; ask for one line early and the handler waits for the next hblank.
    sta MMC3_IRQOFF     ; acknowledge a pending IRQ
    ldx _irq_split
    beq @done
    dex
    stx MMC3_IRQLATCH
    sta MMC3_IRQRELOAD
    sta MMC3_IRQON

@done:
    jsr snd_update      ; music + effects, every frame even while C owns the PPU
    inc _frame_count
    pla
    tay
    pla
    tax
    pla
    rti

irq:                    ; screen split: background patterns from $1000 below
    pha                 ; fired at ~dot 260 of line _irq_split - 2
    txa
    pha
    ldx #IRQ_DELAY      ; wait ~one line: the write must land between dot 256
@delay:                 ; (pixels done) and dot 320 (next line's first tiles)
    dex                 ; of line _irq_split - 1
    bne @delay
    lda _ppu_ctrl
    ora #$10
    sta PPUCTRL
    sta MMC3_IRQOFF     ; acknowledge and disable until the next NMI
    pla
    tax
    pla
    rti

; void ppu_wait_nmi(void) - wait for the next NMI
_ppu_wait_nmi:
    lda _frame_count
@wait:
    cmp _frame_count
    beq @wait
    rts

; void ppu_on(void) - rendering on from the next frame (bg + sprites)
_ppu_on:
    lda #$1E
    sta _ppu_mask
    lda #0
    sta _ppu_direct     ; the NMI owns the PPU again
    jmp _ppu_wait_nmi

; void ppu_off(void) - rendering off at the next vblank, then C owns the PPU
_ppu_off:
    lda #0
    sta _ppu_mask
    jsr _ppu_wait_nmi   ; NMI writes PPUMASK = 0
    lda #1
    sta _ppu_direct
    rts

;-----------------------------------------------------------------------------
.segment "VECTORS"
    .word nmi, reset, irq
