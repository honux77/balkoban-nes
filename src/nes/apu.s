; balkoban-nes - APU sound driver: music (3 voices) + sound effects
;
; Port of the MSX PSG driver (balkoban/src/sound.c): same byte code (see
; tools/mml2c.py), same envelopes, drums and effect behaviour. Runs from the
; NMI (snd_update), so music never stutters while the main code draws or
; loads. The main code only posts requests (src/sound.c).
;
; Voices -> APU:  A = pulse 1 (sound effects take it over while playing)
;                 B = pulse 2      C = triangle (on/off only, no volume)
;                 hat/snare on any voice -> noise; kick = falling tone on the
;                 voice's own channel (as on the MSX)
; Song data lives in PRG banks mapped at $A000 only while snd_update runs;
; the main code's $A000 bank and bank-select value are restored afterwards.

.export snd_update, _snd_init
.export _snd_song_req, _snd_active
.export _snd_sfx_req, _snd_sfx_period, _snd_sfx_vol, _snd_sfx_len
.export _snd_out
.import _g_song_bank, _g_song_chan, _g_pulse_period, _g_tri_period
.import _bank_a000, _mmc3_sel

MMC3_SELECT = $8000
MMC3_DATA   = $8001

K_SILENT = 0
K_TONE   = 1
K_HAT    = 2
K_SNARE  = 3
K_KICK   = 4

NO_REQ   = $FF
STOP_REQ = $FE

.segment "ZEROPAGE"
snd_ptr:  .res 2

.segment "BSS"
; requests from the main code (written last = commit)
_snd_song_req:   .res 1     ; NO_REQ, STOP_REQ or a song id
_snd_active:     .res 1     ; non-zero while any voice runs
_snd_sfx_req:    .res 1     ; 1 = start the effect below
_snd_sfx_period: .res 2     ; MSX PSG period (NES pulse period + 1)
_snd_sfx_vol:    .res 1     ; 0-15, MSX scale
_snd_sfx_len:    .res 1     ; frames

; voices
v_ptr_lo:  .res 3
v_ptr_hi:  .res 3           ; 0 = voice finished
v_loop_lo: .res 3
v_loop_hi: .res 3
v_wait:    .res 3
v_vol:     .res 3
v_env:     .res 3
v_age:     .res 3
v_note:    .res 3
v_kind:    .res 3

snd_bank:  .res 1           ; PRG bank of the current song
sfx_left:  .res 1
sfx_age:   .res 1
sfx_vol:   .res 1
sfx_per:   .res 2
jumps:     .res 1
tmp:       .res 1
any:       .res 1

; this frame's channel output; also read by tools/test_sound.py
_snd_out:
out_p1_lo:  .res 1
out_p1_hi:  .res 1
out_p1_vol: .res 1          ; MSX scale 0-15 (converted when written)
out_p2_lo:  .res 1
out_p2_hi:  .res 1
out_p2_vol: .res 1
out_tr_lo:  .res 1
out_tr_hi:  .res 1
out_tr_on:  .res 1
out_ns_per: .res 1          ; noise period index 0-15
out_ns_vol: .res 1
last_p1_hi: .res 1          ; $4003/$4007/$400B are only rewritten when the
last_p2_hi: .res 1          ; high bits change (a write restarts the waveform)
last_tr_hi: .res 1

.code

;-----------------------------------------------------------------------------
; void snd_init(void) - silence everything, enable the channels
_snd_init:
    lda #NO_REQ
    sta _snd_song_req
    lda #0
    sta _snd_active
    sta _snd_sfx_req
    sta sfx_left
    ldx #2
@v: sta v_ptr_hi,x
    sta v_wait,x
    sta v_kind,x
    dex
    bpl @v
    lda #$0F
    sta $4015           ; pulse 1, 2, triangle, noise on
    lda #$30
    sta $4000           ; constant volume 0, length halted
    sta $4004
    sta $400C
    lda #$80
    sta $4008           ; triangle: control on, linear counter 0 = silent
    lda #$08
    sta $4001           ; sweep off (negate set: no low-note muting)
    sta $4005
    sta $4003           ; load the length counters once (halted after that)
    sta $4007
    sta $400B
    sta $400F
    sta last_p1_hi
    sta last_p2_hi
    sta last_tr_hi
    rts

;-----------------------------------------------------------------------------
; snd_update - once per frame from the NMI. Uses A, X, Y, snd_ptr.
snd_update:
    ; --- requests
    lda _snd_song_req
    cmp #NO_REQ
    beq @no_req
    ldx #NO_REQ
    stx _snd_song_req
    cmp #STOP_REQ
    bne @start
    jsr song_stop
    jmp @no_req
@start:
    jsr song_start
@no_req:
    lda _snd_sfx_req
    beq @no_sfx
    lda #0
    sta _snd_sfx_req
    sta sfx_age
    lda _snd_sfx_period
    sta sfx_per
    lda _snd_sfx_period+1
    sta sfx_per+1
    lda _snd_sfx_vol
    sta sfx_vol
    lda _snd_sfx_len
    sta sfx_left
@no_sfx:

    ; --- song bank in at $A000 (restored at the end)
    lda #7
    sta MMC3_SELECT
    lda snd_bank
    sta MMC3_DATA

    ; --- clear outputs
    lda #0
    sta out_p1_vol
    sta out_p2_vol
    sta out_tr_on
    sta out_ns_vol
    sta any

    ; --- sequencer + per-voice output
    ldx #0
@voice:
    lda v_ptr_hi,x
    ora v_wait,x
    beq @idle
    lda #1
    sta any
    lda v_wait,x
    beq @no_wait
    dec v_wait,x
    inc v_age,x
@no_wait:
    lda v_wait,x
    bne @idle
    lda v_ptr_hi,x
    beq @idle
    jsr voice_next
@idle:
    jsr voice_out
    inx
    cpx #3
    bne @voice
    lda any
    sta _snd_active

    ; --- sound effect owns pulse 1
    lda sfx_left
    beq @no_fx
    dec sfx_left
    inc sfx_age
    lda sfx_per
    sta out_p1_lo
    lda sfx_per+1
    sta out_p1_hi
    lda sfx_vol
    sta out_p1_vol
    lda sfx_age
    and #1
    bne @no_fx
    lda sfx_vol
    cmp #5
    bcc @no_fx
    dec sfx_vol
@no_fx:

    jsr apu_write

    ; --- restore the main code's $A000 bank and bank-select register
    lda #7
    sta MMC3_SELECT
    lda _bank_a000
    sta MMC3_DATA
    lda _mmc3_sel
    sta MMC3_SELECT
    rts

;-----------------------------------------------------------------------------
; song_start - A = song id
song_start:
    tay
    lda _g_song_bank,y
    sta snd_bank
    ; Y = id * 6 (3 pointers of 2 bytes)
    tya
    asl a
    sta tmp
    asl a
    clc
    adc tmp
    tay
    ldx #0
@ch:
    lda _g_song_chan,y
    sta v_ptr_lo,x
    sta v_loop_lo,x
    iny
    lda _g_song_chan,y
    sta v_ptr_hi,x
    sta v_loop_hi,x
    iny
    lda #12
    sta v_vol,x
    lda #0
    sta v_env,x
    sta v_kind,x
    sta v_wait,x
    sta v_age,x
    inx
    cpx #3
    bne @ch
    lda #1
    sta _snd_active
    rts

song_stop:
    lda #0
    ldx #2
@v: sta v_ptr_hi,x
    sta v_kind,x
    sta v_wait,x
    dex
    bpl @v
    rts

;-----------------------------------------------------------------------------
; voice_next - X = voice; read byte code until a note, rest or drum
voice_next:
    lda #0
    sta jumps
    lda v_ptr_lo,x
    sta snd_ptr
    lda v_ptr_hi,x
    sta snd_ptr+1
    ldy #0
@loop:
    lda (snd_ptr),y
    iny
    cmp #$60
    bcs @not_note
    sta v_note,x                ; $00-$5F note + length
    lda #K_TONE
    bne @event                  ; always
@not_note:
    cmp #$64
    bcs @cmd
    sec                         ; $60 rest, $61 hat, $62 snare, $63 kick (+ length)
    sbc #$60
    beq @event                  ; K_SILENT = 0
    clc
    adc #K_HAT - 1
@event:
    sta v_kind,x
    lda (snd_ptr),y
    iny
    sta v_wait,x
    lda #0
    sta v_age,x
    ; save the pointer
    tya
    clc
    adc snd_ptr
    sta v_ptr_lo,x
    lda snd_ptr+1
    adc #0
    sta v_ptr_hi,x
    rts
@cmd:
    sta tmp
    and #$F0
    cmp #$70
    bne @not_vol
    lda tmp                     ; $7v volume
    and #$0F
    sta v_vol,x
    jmp @loop
@not_vol:
    cmp #$80
    bne @not_env
    lda tmp                     ; $8e envelope
    and #$0F
    sta v_env,x
    jmp @loop
@not_env:
    lda tmp
    cmp #$FD
    bne @not_mark
    tya                         ; $FD loop point = next byte
    clc
    adc snd_ptr
    sta v_loop_lo,x
    lda snd_ptr+1
    adc #0
    sta v_loop_hi,x
    jmp @loop
@not_mark:
    cmp #$FE
    bne @end
    inc jumps                   ; $FE jump to the loop point
    lda jumps
    cmp #3
    bcs @end                    ; empty loop: stop this voice
    lda v_loop_lo,x
    sta snd_ptr
    lda v_loop_hi,x
    sta snd_ptr+1
    ldy #0
    jmp @loop
@end:                           ; $FF end
    lda #0
    sta v_ptr_hi,x
    sta v_kind,x
    sta v_wait,x
    rts

;-----------------------------------------------------------------------------
; voice_out - X = voice; this voice's contribution to the outputs
voice_out:
    lda v_kind,x
    cmp #K_TONE
    beq @tone
    cmp #K_HAT
    beq @hat
    cmp #K_SNARE
    beq @snare
    cmp #K_KICK
    beq @kick
    rts

@hat:                           ; vol = age < 3 ? 9 - 3*age : 0, high noise
    lda v_age,x
    cmp #3
    bcs @silent
    sta tmp
    asl a
    adc tmp                     ; 3*age (carry clear: age < 3)
    eor #$FF
    sec
    adc #9                      ; 9 - 3*age
    ldy #2
    jmp noise_out
@snare:                         ; vol = age < 6 ? 12 - 2*age : 0, mid noise
    lda v_age,x
    cmp #6
    bcs @silent
    asl a
    eor #$FF
    sec
    adc #12
    ldy #8
    jmp noise_out
@silent:
    rts

@kick:                          ; period 900 + 500*age, vol age < 5 ? 14 - 3*age : 0
    lda v_age,x
    cmp #5
    bcs @silent
    sta tmp
    asl a
    adc tmp
    eor #$FF
    sec
    adc #14
    pha                         ; volume
    lda v_age,x
    asl a                       ; table of kick periods (NES = MSX - 1)
    tay
    lda kick_period,y
    sta tmp
    lda kick_period+1,y
    tay                         ; Y = high, tmp = low
    pla
    jmp chan_out

@tone:
    jsr tone_volume             ; A = volume
    pha
    lda v_note,x
    asl a
    tay
    cpx #2
    beq @tri
    lda _g_pulse_period,y
    sta tmp
    lda _g_pulse_period+1,y
    tay
    pla
    jmp chan_out
@tri:
    lda _g_tri_period,y
    sta tmp
    lda _g_tri_period+1,y
    tay
    pla
    jmp chan_out

; noise_out - A = volume (MSX scale), Y = noise period index; louder hit wins
noise_out:
    cmp out_ns_vol
    bcc @quiet
    sta out_ns_vol
    sty out_ns_per
@quiet:
    rts

; chan_out - X = voice, A = volume, tmp/Y = period low/high
chan_out:
    cpx #1
    beq @p2
    bcs @tr
    sta out_p1_vol
    lda tmp
    sta out_p1_lo
    sty out_p1_hi
    rts
@p2:
    sta out_p2_vol
    lda tmp
    sta out_p2_lo
    sty out_p2_hi
    rts
@tr:
    cmp #0
    beq @off
    lda #1
    sta out_tr_on
    lda tmp
    sta out_tr_lo
    sty out_tr_hi
@off:
    rts

; tone_volume - X = voice; A = volume after the envelope (MSX sound.c)
tone_volume:
    lda v_env,x
    cmp #1
    beq @pluck
    cmp #2
    beq @soft
    cmp #3
    beq @accent
    lda v_vol,x
    rts
@pluck:                         ; d = age/2; d >= vol - vol/4 ? vol/4 : vol - d
    lda v_vol,x
    lsr a
    lsr a
    sta tmp                     ; vol/4
    lda v_vol,x
    sec
    sbc tmp                     ; vol - vol/4
    sta jumps                   ; (free here) limit
    lda v_age,x
    lsr a                       ; d
    cmp jumps
    bcs @quarter
    eor #$FF
    sec
    adc v_vol,x                 ; vol - d
    rts
@quarter:
    lda tmp
    rts
@soft:                          ; d = age/8; d >= vol/2 ? vol/2 : vol - d
    lda v_vol,x
    lsr a
    sta tmp                     ; vol/2
    lda v_age,x
    lsr a
    lsr a
    lsr a
    cmp tmp
    bcs @half
    eor #$FF
    sec
    adc v_vol,x
    rts
@half:
    lda tmp
    rts
@accent:                        ; age < 3 || vol < 3 ? vol : vol - 3
    lda v_vol,x
    cmp #3
    bcc @full
    ldy v_age,x
    cpy #3
    bcc @full
    sbc #3                      ; carry set from cmp
@full:
    rts

;-----------------------------------------------------------------------------
; apu_write - outputs -> APU registers
apu_write:
    ldy out_p1_vol
    lda vol_tab,y
    ora #$B0                    ; 50% duty, length halted, constant volume
    sta $4000
    lda out_p1_lo
    sta $4002
    lda out_p1_hi
    cmp last_p1_hi
    beq @p1_same
    sta last_p1_hi
    ora #$08
    sta $4003
@p1_same:
    ldy out_p2_vol
    lda vol_tab,y
    ora #$B0
    sta $4004
    lda out_p2_lo
    sta $4006
    lda out_p2_hi
    cmp last_p2_hi
    beq @p2_same
    sta last_p2_hi
    ora #$08
    sta $4007
@p2_same:
    lda out_tr_on
    beq @tr_off
    lda #$FF                    ; control on, linear counter 127
    sta $4008
    lda out_tr_lo
    sta $400A
    lda out_tr_hi
    cmp last_tr_hi
    beq @tr_done
    sta last_tr_hi
    ora #$08
    sta $400B
    jmp @tr_done
@tr_off:
    lda #$80                    ; linear counter reloads to 0: silent
    sta $4008
@tr_done:
    ldy out_ns_vol
    lda vol_tab,y
    ora #$30
    sta $400C
    lda out_ns_per
    sta $400E
    rts

; AY volume steps are logarithmic, the APU's linear: 1.5 dB per step
vol_tab:
    .byte 0, 1, 2, 2, 2, 3, 3, 4, 4, 5, 6, 8, 9, 11, 13, 15

; kick periods for age 0-4: 900 + 500*age (MSX), clamped to 11 bits, minus 1
kick_period:
    .word 899, 1399, 1899, 2047, 2047
