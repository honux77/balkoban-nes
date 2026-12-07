// balkoban-nes - name table, text, metatiles, sprites, palettes
//
// Same API as the MSX video.c. Every VRAM write goes straight to the PPU
// while the screen is off (after cls()) and through the NMI update buffer
// once it is on, so screens can be drawn in one go and then updated live.
#include "balkoban.h"

#define NT(x, y)  (VRAM_NT0 + ((u16)(y) << 5) + (x))

static u8 s_attr[64];     // attribute table shadow (2 bits per 16x16 area)
static u8 s_big_next;     // next free pattern for print_big
static u8 s_chr;          // character whose palettes are in sprite palettes 0, 1
static bool s_penguin;
static u8 s_tile[16];     // CHR build buffer

// OAM slots: 0-3 player (layer A left/right, layer B left/right), 4-5 crate or penguin
#define OAM_PLAYER  0
#define OAM_BOX     16

//-----------------------------------------------------------------------------
// VRAM writes

static void vbuf_put(u16 addr, const u8* src, u8 n) {
    u8 len, i;
    while (vbuf_len + n + 3 > VBUF_SIZE)
        ppu_wait_nmi();                 // the NMI empties the buffer
    len = vbuf_len;
    vbuf[len] = (u8)(addr >> 8);
    vbuf[len + 1] = (u8)addr;
    vbuf[len + 2] = n;
    for (i = 0; i < n; i++)
        vbuf[len + 3 + i] = src[i];
    vbuf_len = len + 3 + n;             // commit
}

static void vram_put(u16 addr, const u8* src, u8 n) {
    if (ppu_direct) vram_write(addr, src, n);
    else            vbuf_put(addr, src, n);
}

static void set_attr(u8 x, u8 y, u8 pal) {
    u8 i = ((y >> 2) << 3) | (x >> 2);
    u8 shift = ((y & 2) << 1) | (x & 2);
    u8 a = (u8)((s_attr[i] & ~(3 << shift)) | (pal << shift));
    if (a != s_attr[i]) {
        s_attr[i] = a;
        vram_put(VRAM_AT0 + i, &a, 1);
    }
}

//-----------------------------------------------------------------------------
// CHR + palettes

// Font tile from 1 bpp: colour 1 (white) or colour 2 (yellow)
static void font_tile(u8 pat, const u8* bits, bool yellow) {
    u8 i;
    for (i = 0; i < 8; i++) {
        s_tile[i]     = yellow ? 0 : bits[i];
        s_tile[i + 8] = yellow ? bits[i] : 0;
    }
    vram_write((u16)pat << 4, s_tile, 16);
}

void video_reload(void) {
    u8 c, bank = bank_a000;
    bank_set_a000(GFX_BANK);
    vram_write(0x0000, g_tile_chr, sizeof(g_tile_chr));
    for (c = 0; c < 64; c++) {
        font_tile(32 + c, g_font + (u16)c * 8, false);
        font_tile(32 + PAT_HILITE + c, g_font + (u16)c * 8, true);
    }
    vram_write(0x1000, g_spr_chr, sizeof(g_spr_chr));
    bank_set_a000(bank);

    for (c = 0; c < 16; c++) pal_buf[c] = g_bg_pal[c];
    for (c = 0; c < 4; c++) {
        pal_buf[24 + c] = g_spr_crate_pal[c];
        pal_buf[28 + c] = g_spr_penguin_pal[c];
    }
    s_chr = 0xFF;
    sprite_character(0);
    pal_dirty = 1;
}

void video_init(void) {
    s_penguin = false;
    cls();
    video_reload();
}

void palette_set(u8 idx, u8 color) {
    pal_buf[idx] = color;
    pal_dirty = 1;
}

void palette_restore(u8 idx) {
    palette_set(idx, g_bg_pal[idx]);
}

void floor_theme(u8 theme) {
    const u8* t = g_floor_theme[theme % FLOOR_THEMES];
    pal_buf[PAL_FLOOR * 4 + 1] = t[0];
    pal_buf[PAL_FLOOR * 4 + 2] = t[1];
    pal_buf[PAL_FLOOR * 4 + 3] = t[2];
    pal_dirty = 1;
}

//-----------------------------------------------------------------------------
// Screen

void wait_frame(void) {
    if (ppu_direct) ppu_on();   // screen was drawn with rendering off
    else ppu_wait_nmi();
}

void cls(void) {
    u8 i;
    if (!ppu_direct) ppu_off();
    vram_fill(VRAM_NT0, PAT_BLANK, 960);
    vram_fill(VRAM_AT0, 0xFF, 64);         // everything starts as text (P3)
    for (i = 0; i < 64; i++) s_attr[i] = 0xFF;
    for (i = 0; i < 64; i++) OAM[i << 2] = 0xFF;   // all sprites off screen
    s_penguin = false;
    s_big_next = PAT_BIG;
}

void put_char(u8 x, u8 y, u8 pat) {
    vram_put(NT(x, y), &pat, 1);
}

void put_pats(u8 x, u8 y, const u8* pats, u8 n) {
    vram_put(NT(x, y), pats, n);
}

static void print_add(u8 x, u8 y, const c8* str, u8 add) {
    u8 buf[SCR_W], n = 0;
    while (*str && n < SCR_W) {
        u8 c = (u8)*str++;
        if (c >= 'a' && c <= 'z') c -= 32;
        if (c < 32 || c >= 96) c = '?';
        buf[n++] = c + add;
    }
    vram_put(NT(x, y), buf, n);
}

void print(u8 x, u8 y, const c8* str)    { print_add(x, y, str, 0); }
void print_hi(u8 x, u8 y, const c8* str) { print_add(x, y, str, PAT_HILITE); }

void print_center(u8 y, const c8* str, bool hi) {
    u8 len = 0;
    while (str[len]) len++;
    print_add((u8)(SCR_W - len) >> 1, y, str, hi ? PAT_HILITE : 0);
}

void print_num(u8 x, u8 y, u16 val, u8 digits, bool hi) {
    c8 buf[6];
    u8 i;
    buf[digits] = 0;
    for (i = digits; i--;) {
        buf[i] = (c8)('0' + (u8)(val % 10));
        val /= 10;
    }
    print_add(x, y, buf, hi ? PAT_HILITE : 0);
}

void clear_row(u8 y) {
    static const u8 blank[SCR_W] = { 0 };
    vram_put(NT(0, y), blank, SCR_W);
}

void put_metatile(u8 x, u8 y, u8 tile) {
    u8 p[2];
    p[0] = tile << 2;
    p[1] = p[0] + 1;
    vram_put(NT(x, y), p, 2);
    p[0] += 2;
    p[1] += 2;
    vram_put(NT(x, y + 1), p, 2);
    set_attr(x, y, g_tile_pal[tile]);
}

// Double every bit of a nibble: 0b1011 -> 0b11001111
static u8 widen(u8 n) {
    u8 r = 0, i;
    for (i = 0; i < 4; i++)
        if (n & (1 << i)) r |= (u8)(3 << (i * 2));
    return r;
}

// Letters at 2x scale from the font, yellow (colour 2) fading to orange
// (colour 3). 4 patterns per letter from PAT_BIG (8 letters per screen).
void print_big(u8 x, u8 y, const c8* str) {
    u8 i, q, bank = bank_a000;
    bank_set_a000(GFX_BANK);              // g_font
    while (*str && s_big_next) {
        const u8* g = g_font + (u16)((u8)*str++ - 32) * 8;
        for (q = 0; q < 4; q++) {           // TL, TR, BL, BR
            for (i = 0; i < 8; i++) {
                u8 row = g[(q >> 1) * 4 + (i >> 1)];
                u8 bits = widen((q & 1) ? (row & 0x0F) : (row >> 4));
                bool orange = ((q >> 1) * 8 + i) >= 9;
                s_tile[i] = orange ? bits : 0;        // plane 0
                s_tile[i + 8] = bits;                 // plane 1
            }
            vram_write((u16)(s_big_next + q) << 4, s_tile, 16);
        }
        put_char(x,     y,     s_big_next);
        put_char(x + 1, y,     s_big_next + 1);
        put_char(x,     y + 1, s_big_next + 2);
        put_char(x + 1, y + 1, s_big_next + 3);
        s_big_next += 4;   // wraps to 0 after 255 -> loop stops
        x += 2;
    }
    bank_set_a000(bank);
}

//-----------------------------------------------------------------------------
// Sprites (8x16, tiles 2k/2k+1 in the $1000 table -> OAM tile = 2k | 1)

static void oam_set(u8 slot, u8 x, u8 y, u8 spr, u8 attr) {
    u8* o = OAM + slot;
    o[0] = y - 1;          // the PPU draws sprites one line lower
    o[1] = (u8)(spr << 1) | 1;
    o[2] = attr;
    o[3] = x;
}

void sprite_character(u8 c) {
    u8 i;
    if (c == s_chr) return;
    s_chr = c;
    for (i = 0; i < 8; i++) pal_buf[16 + i] = g_spr_char_pal[c][i];
    pal_dirty = 1;
}

void sprite_player(u8 x, u8 y, u8 dir, u8 frame) {
    u8 k = s_chr * SPR_PER_CHAR + (dir * GFX_FRAMES + frame) * 4;
    oam_set(OAM_PLAYER,      x,     y, k,     0);   // layer A, palette 0
    oam_set(OAM_PLAYER + 4,  x + 8, y, k + 1, 0);
    oam_set(OAM_PLAYER + 8,  x,     y, k + 2, 1);   // layer B, palette 1
    oam_set(OAM_PLAYER + 12, x + 8, y, k + 3, 1);
}

void sprite_hide(void) {
    u8 i;
    for (i = 0; i < 16; i += 4) OAM[OAM_PLAYER + i] = 0xFF;
}

void sprite_box(u8 x, u8 y) {
    oam_set(OAM_BOX,     x,     y, SPR_CRATE,     2);
    oam_set(OAM_BOX + 4, x + 8, y, SPR_CRATE + 1, 2);
}

void sprite_box_hide(void) {
    OAM[OAM_BOX] = 0xFF;
    OAM[OAM_BOX + 4] = 0xFF;
}

void sprite_penguin(u8 x, u8 y) {
    oam_set(OAM_BOX,     x,     y, SPR_PENGUIN,     3);
    oam_set(OAM_BOX + 4, x + 8, y, SPR_PENGUIN + 1, 3);
    s_penguin = true;
}

void sprite_penguin_hide(void) {
    if (!s_penguin) return;
    s_penguin = false;
    sprite_box_hide();
}
