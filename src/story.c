// balkoban-nes - story scenes: placeholder card + Korean text box
//
// The MSX version draws text into a bitmap screen. The NES has no bitmap, so
// the text box is a block of unique tiles in CHR-RAM ($1000 pattern table,
// used for the background during a scene) and every glyph is ORed into a RAM
// copy of the tiles of its line, then the touched tiles are uploaded. Glyphs
// keep their variable width (Galmuri11, same layout as the MSX version).
//
// Screen (32x30 tiles):
//   rows  2-17  illustration area (stage 7); for now a card with the title
//   rows 19-20  speaker name (yellow)
//   rows 21-26  three text lines, 2 tile rows each
// Pattern table $1000 during a scene:
//   0           blank
//   1-32        card title (16 tiles x 2 rows)
//   33-52       speaker name (10 x 2)
//   53-220      text lines (28 x 2, three times)
//   221-227     "next page" mark, card frame
#include "balkoban.h"
#include "story.h"
#include "music.h"

// Called from other banks: these stay in the fixed bank
u8 g_story_next;           // scene to play on STATE_STORY (0xFF = none)
static u16 s_seen;         // bit per scene
static bool s_from_gallery; // scene started from the STORY menu
static u8 s_gallery_sel;
static bool s_play_all;     // story mode: scenes run back to back

void story_init(void) {
    s_seen = 0;
    s_gallery_sel = 0;
    s_from_gallery = false;
    s_play_all = false;
    g_story_next = 0xFF;
}

void story_mark_seen(u8 last) {
    s_seen |= (u16)((2u << last) - 1);
}

bool story_seen(u8 scene) {
    return (s_seen & (1u << scene)) != 0;
}

//-----------------------------------------------------------------------------
// The rest runs with BANK_STORY mapped at $8000 (main.c)
#pragma code-name (push, "BANK04")
#pragma rodata-name (push, "BANK04")

#define OP_BGM   0xF0
#define OP_ILL   0xF1
#define OP_PAGE  0xF2
#define OP_END   0xFD
#define OP_NL    0xFE
#define OP_WAIT  0xFF

#define TYPE_FRAMES 2          // frames per glyph while typing
#define CHR_BASE    0x1000     // background pattern table during a scene
#define NT(x, y)    (VRAM_NT0 + ((u16)(y) << 5) + (x))

// Text regions: title (card), name, three lines
enum { R_TITLE, R_NAME, R_LINE0 };
#define T_PROMPT    221
#define T_FRAME     222        // H top, H bottom, V left, V right, TL, TR, BL, BR... (see frame_chr)
#define BOX_ROW     19
#define BOX_COL     2
#define PROMPT_COL  30
#define PROMPT_ROW  26
#define CARD_TOP    2
#define CARD_BOTTOM 17
#define CARD_LEFT   2
#define CARD_RIGHT  29
#define TITLE_COL   8
#define TITLE_ROW   9

static const u8 s_reg_base[5]  = { 1, 33, 53, 109, 165 };
static const u8 s_reg_width[5] = { STORY_TITLE_TILES, STORY_NAME_TILES,
                                   STORY_TEXT_TILES, STORY_TEXT_TILES, STORY_TEXT_TILES };
static const u8 s_reg_col[5]   = { TITLE_COL, BOX_COL, BOX_COL, BOX_COL, BOX_COL };
static const u8 s_reg_row[5]   = { TITLE_ROW, BOX_ROW, BOX_ROW + 2, BOX_ROW + 4, BOX_ROW + 6 };
static const u8 s_reg_plane[5] = { 8, 8, 0, 0, 0 };   // plane 1 = yellow, plane 0 = white

// Card frame colour per illustration (just so cards differ until stage 7)
static const u8 s_card_col[8] = { 0x21, 0x27, 0x2A, 0x24, 0x26, 0x2C, 0x28, 0x23 };


#pragma bss-name (push, "WRAMBSS")
static u8 s_code[SCENE_MAX_BYTES];
static u8 s_line[STORY_TEXT_TILES * 16];   // tiles of the current region, 16 rows per column
#pragma bss-name (pop)

static u8 s_glyph[GLYPH_ROWS * 2];
static u8 s_pal[16];
static u8 s_reg;            // region s_line holds
static const u8* s_pc;
static bool s_skip;         // B pressed: leave the scene
static u8 s_scene;

//-----------------------------------------------------------------------------
// Palette fades: level 0 = black .. 4 = full (one NES brightness row per step)

static void set_fade(u8 level) {
    u8 i, c, sub = (u8)((4 - level) << 4);
    // (written as plain ifs: cc65 2.18 -Oirs miscompiled the ?: version)
    for (i = 0; i < 16; i++) {
        c = s_pal[i];
        if (c < sub) c = 0x0F;
        else c -= sub;
        if ((c & 0x0F) >= 0x0D) c = 0x0F;
        pal_buf[i] = c;
    }
    pal_dirty = 1;
}

static void fade(bool in) {
    u8 i;
    for (i = 0; i <= 4; i++) {
        set_fade(in ? i : (u8)(4 - i));
        wait_frame(); wait_frame(); wait_frame();
    }
}

//-----------------------------------------------------------------------------
// Frame / input

// One frame; true if A or Start was pressed. B skips the scene.
static bool frame(void) {
    wait_frame();
    ctrl_update();
    if (g_pressed & BTN_BACK) s_skip = true;
    return (g_pressed & BTN_OK) != 0;
}

//-----------------------------------------------------------------------------
// Text

static void region_start(u8 r) {
    u16 i;
    s_reg = r;
    for (i = 0; i < sizeof(s_line); i++) s_line[i] = 0;
}

// OR glyph g into the current region at pixel x and upload the tiles it
// touches (and point the name table at them). Returns the advance.
static u8 draw_glyph(u16 g, u8 x) {
    u8 r, c, sh, adv, w, tx, tx_end, base, plane;
    u8 nt[3];
    u8* col;
    const u8* p = s_glyph;

    bank_copy(STORY_GLYPH_BANK, g_glyph_bits + g * (GLYPH_ROWS * 2), s_glyph, GLYPH_ROWS * 2);
    adv = g_glyph_width[g];
    w = s_reg_width[s_reg];
    tx = x >> 3;
    sh = x & 7;
    if (tx >= w) return adv;
    for (r = 0; r < GLYPH_ROWS; r++, p += 2) {
        col = s_line + ((u16)tx << 4) + r + 1;      // glyph rows 1..13 of the 16
        col[0] |= (u8)(p[0] >> sh);
        if (tx + 1 < w) col[16] |= (u8)((p[0] << (8 - sh)) | (p[1] >> sh));
        if (tx + 2 < w && sh) col[32] |= (u8)(p[1] << (8 - sh));
    }
    tx_end = (u8)((x + adv - 1) >> 3);
    if (tx_end >= w) tx_end = w - 1;

    base = s_reg_base[s_reg];
    plane = s_reg_plane[s_reg];
    for (c = tx; c <= tx_end; c++) {
        col = s_line + ((u16)c << 4);
        vram_put(CHR_BASE + ((u16)(base + c) << 4) + plane, col, 8);
        vram_put(CHR_BASE + ((u16)(base + w + c) << 4) + plane, col + 8, 8);
    }
    for (c = tx; c <= tx_end; c++) nt[c - tx] = base + c;
    vram_put(NT(s_reg_col[s_reg] + tx, s_reg_row[s_reg]), nt, (u8)(tx_end - tx + 1));
    for (c = tx; c <= tx_end; c++) nt[c - tx] = base + w + c;
    vram_put(NT(s_reg_col[s_reg] + tx, s_reg_row[s_reg] + 1), nt, (u8)(tx_end - tx + 1));
    return adv;
}

// Next glyph id at s_pc, or an opcode as CODE(op)
#define CODE(op) (0xFF00u | (op))
static u16 next_code(const u8** pc) {
    u8 b = *(*pc)++;
    if (b >= 0xE0 && b < 0xF0)
        return ((u16)(b & 0x0F) << 8) | *(*pc)++;
    if (b >= 0xF0)
        return CODE(b);
    return b;
}

static void box_clear(void) {
    u8 y;
    for (y = BOX_ROW; y < BOX_ROW + 8; y++) clear_row(y);
}

static void prompt(bool on) {
    put_char(PROMPT_COL, PROMPT_ROW, on ? T_PROMPT : 0);
}

// Show one page (s_pc just after OP_PAGE)
static void run_page(void) {
    u8 x = 0, t, line = 0;
    bool fast = false;
    u16 c;

    box_clear();
    region_start(R_NAME);
    while ((c = next_code(&s_pc)) != CODE(OP_NL))
        x += draw_glyph(c, x);
    region_start(R_LINE0);
    x = 0;
    while ((c = next_code(&s_pc)) != CODE(OP_WAIT)) {
        if (c == CODE(OP_NL)) {
            if (++line < 3) region_start(R_LINE0 + line);
            x = 0;
            continue;
        }
        x += draw_glyph(c, x);
        if (!fast)
            for (t = 0; t < TYPE_FRAMES; t++)
                if (frame()) fast = true;
        if (s_skip) return;
    }
    for (t = 0; ; t++) {                        // wait for A, blinking mark
        if ((t & 31) == 0) prompt(true);
        if ((t & 31) == 16) prompt(false);
        if (frame()) break;
        if (s_skip) return;
    }
    prompt(false);
    SFX_CURSOR();
}

//-----------------------------------------------------------------------------
// Screen

// Prompt mark and card frame tiles (drawn while the screen is off).
// (One plain table: cc65 2.18 -Oirs broke the C stack with a ?: here.)
static const u8 s_frame_rows[8][8] = {
    { 0, 0, 0, 0xFF, 0, 0, 0, 0 },                          // top edge
    { 0, 0, 0, 0, 0xFF, 0, 0, 0 },                          // bottom edge
    { 0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x10 },     // left edge
    { 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08 },     // right edge
    { 0, 0, 0, 0x1F, 0x10, 0x10, 0x10, 0x10 },              // corners TL TR BL BR
    { 0, 0, 0, 0xF8, 0x08, 0x08, 0x08, 0x08 },
    { 0x10, 0x10, 0x10, 0x10, 0x1F, 0, 0, 0 },
    { 0x08, 0x08, 0x08, 0x08, 0xF8, 0, 0, 0 },
};
static const u8 s_prompt_chr[16] = { 0, 0, 0xFE, 0x7C, 0x38, 0x10, 0, 0,  0, 0, 0, 0, 0, 0, 0, 0 };

static void frame_chr(void) {
    u8 i;
    u16 a = CHR_BASE + ((u16)T_FRAME << 4);
    vram_write(CHR_BASE + ((u16)T_PROMPT << 4), s_prompt_chr, 16);
    for (i = 0; i < 8; i++) {
        vram_write(a, s_frame_rows[i], 8);          // colour 3: both planes
        vram_write(a + 8, s_frame_rows[i], 8);
        a += 16;
    }
}

// Placeholder for illustration i (stage 7): frame + scene title
static void draw_card(u8 i) {
    u8 y, x, w;
    u16 c;
    const u8* pc;
    u8 titles[64];

    cls();                                       // screen off
    vram_fill(VRAM_AT0, 0x55, 32);               // rows 0-15: palette 1 (card)
    vram_fill(VRAM_AT0 + 32, 0x05, 8);           // rows 16-17: palette 1, 18-19: palette 0
    vram_fill(VRAM_AT0 + 40, 0x00, 24);          // text box: palette 0
    put_char(CARD_LEFT, CARD_TOP, T_FRAME + 4);
    put_char(CARD_RIGHT, CARD_TOP, T_FRAME + 5);
    put_char(CARD_LEFT, CARD_BOTTOM, T_FRAME + 6);
    put_char(CARD_RIGHT, CARD_BOTTOM, T_FRAME + 7);
    vram_fill(NT(CARD_LEFT + 1, CARD_TOP), T_FRAME, CARD_RIGHT - CARD_LEFT - 1);
    vram_fill(NT(CARD_LEFT + 1, CARD_BOTTOM), T_FRAME + 1, CARD_RIGHT - CARD_LEFT - 1);
    for (y = CARD_TOP + 1; y < CARD_BOTTOM; y++) {
        put_char(CARD_LEFT, y, T_FRAME + 2);
        put_char(CARD_RIGHT, y, T_FRAME + 3);
    }

    // scene title, centred in the 16-tile title region
    bank_copy(STORY_CODE_BANK, g_scene_titles + g_scene_title_off[s_scene], titles, sizeof(titles));
    pc = titles;
    w = 0;
    while ((c = next_code(&pc)) != CODE(OP_END)) w += g_glyph_width[c];
    region_start(R_TITLE);
    pc = titles;
    x = (u8)((STORY_TITLE_TILES * 8 - w) >> 1);
    while ((c = next_code(&pc)) != CODE(OP_END)) x += draw_glyph(c, x);

    s_pal[4 + 3] = s_card_col[i & 7];
}

static void screen_setup(void) {
    u8 i;
    cls();
    ppu_ctrl |= 0x10;                            // background patterns from $1000
    vram_fill(CHR_BASE, 0, 0x1000);
    frame_chr();
    for (i = 0; i < 16; i++) s_pal[i] = 0x0F;
    s_pal[1] = 0x30; s_pal[2] = 0x38; s_pal[3] = 0x30;    // text box
    s_pal[5] = 0x30; s_pal[6] = 0x38; s_pal[7] = 0x21;    // card
    set_fade(0);
}

static void screen_restore(void) {
    cls();
    ppu_ctrl &= (u8)~0x10;
    video_init();
}

static void story_play(u8 scene) {
    bool shown = false;   // something is on screen (faded in)
    u8 op;

    if (!s_from_gallery) s_seen |= 1u << scene;   // story mode doesn't spoil the game
    s_skip = false;
    s_scene = scene;
    ctrl_wait_release();
    screen_setup();
    bank_copy(STORY_CODE_BANK, g_scene_code + g_scene_offset[scene], s_code, g_scene_size[scene]);
    s_pc = s_code;

    while (!s_skip && (op = *s_pc++) != OP_END) {
        switch (op) {
        case OP_BGM:
            music_play(*s_pc++);
            break;
        case OP_ILL:
            if (shown) fade(false);
            draw_card(*s_pc++);
            set_fade(0);
            wait_frame();                        // screen on, still black
            fade(true);
            shown = true;
            break;
        case OP_PAGE:
            if (!shown) { wait_frame(); fade(true); shown = true; }
            run_page();
            break;
        }
    }
    fade(false);
    ctrl_wait_release();
    screen_restore();
}

//-----------------------------------------------------------------------------
// STATE_STORY: play g_story_next, then credits after the ending

static void credits(void) {
    u16 t;
    cls();
    music_play(SONG_ENDING);
    print_big(9, 3, "THE END");
    print_center(8,  "NAMJU & SUYEONG", true);
    print(3, 11, "GAME");   print(11, 11, "HONUX");
    print(3, 12, "ART");    print(11, 12, "G.P. TEE");
    print(3, 13, "MUSIC");  print(11, 13, "C. LAUDE");
    print(3, 14, "TILES");  print(11, 14, "DANI MACCARI");
    print(3, 15, "CHARA");  print(11, 15, "ROUTE1RODENT");
    print(3, 16, "LEVELS"); print(11, 16, "JORDI DOMENECH");
    print(11, 17, "ET AL.");
    print(3, 18, "FONT");   print(11, 18, "GALMURI BY QUIPLE");
    print_center(21, "THANK YOU FOR PLAYING!", true);
    for (t = 0; ; t++) {
        wait_frame();
        ctrl_update();
        if (t > 120 && (g_pressed & (BTN_OK | BTN_BACK))) break;
    }
    ctrl_wait_release();
}

u8 story_run(void) {
    u8 scene = g_story_next;
    g_story_next = 0xFF;
    if (scene < SCENE_COUNT) {
        story_play(scene);
        if (scene == SCENE_ENDING && !s_skip) credits();
    }
    if (s_play_all && !s_skip && scene < SCENE_ENDING) {   // story mode: next scene
        g_story_next = scene + 1;
        return STATE_STORY;
    }
    if (s_from_gallery) return STATE_GALLERY;
    if (scene == SCENE_ENDING) {
        music_play(SONG_TITLE);
        return STATE_TITLE;
    }
    return STATE_SELECT;
}

//-----------------------------------------------------------------------------
// STATE_GALLERY: story mode. Item 0 plays every scene in order (B stops),
// the others replay one scene. Watching here never marks scenes as seen.

#define GAL_X      11
#define GAL_Y      5
#define GAL_ITEMS  (SCENE_COUNT + 1)

static void gallery_line(u8 i, bool hi) {
    u8 y = GAL_Y + i + (i ? 1 : 0);   // blank row under "WATCH ALL"
    void (*pr)(u8, u8, const c8*) = hi ? print_hi : print;
    clear_row(y);
    put_char(GAL_X - 2, y, hi ? (u8)('>' + PAT_HILITE) : ' ');
    if (i == 0) { pr(GAL_X, y, "WATCH ALL"); return; }
    i--;
    if (i == SCENE_PROLOGUE) { pr(GAL_X, y, "PROLOGUE"); return; }
    if (i == SCENE_ENDING)   { pr(GAL_X, y, "ENDING"); return; }
    pr(GAL_X, y, "CHAPTER");
    print_num(GAL_X + 8, y, i, 2, hi);
}

u8 gallery_run(void) {
    u8 i, sel = s_gallery_sel;
    s_from_gallery = false;
    s_play_all = false;
    cls();
    print_center(2, "STORY MODE", true);
    print_center(23, "A:PLAY  B:BACK", false);
    print_center(24, "IN A SCENE  B:STOP", false);
    for (i = 0; i < GAL_ITEMS; i++) gallery_line(i, i == sel);
    if (music_current() != SONG_OPENING || !music_playing()) music_play(SONG_OPENING);
    ctrl_wait_release();
    while (1) {
        u8 old = sel;
        wait_frame();
        ctrl_update();
        if ((g_pressed & BTN_UP) && sel > 0)             sel--;
        if ((g_pressed & BTN_DOWN) && sel < GAL_ITEMS - 1) sel++;
        if (sel != old) {
            SFX_CURSOR();
            gallery_line(old, false);
            gallery_line(sel, true);
        }
        if (g_pressed & BTN_OK) {
            SFX_OK();
            s_gallery_sel = sel;
            s_from_gallery = true;
            s_play_all = (sel == 0);
            g_story_next = sel ? sel - 1 : SCENE_PROLOGUE;
            return STATE_STORY;
        }
        if (g_pressed & BTN_BACK) {
            s_gallery_sel = 0;
            music_play(SONG_TITLE);
            return STATE_TITLE;
        }
    }
}

#pragma rodata-name (pop)
#pragma code-name (pop)
