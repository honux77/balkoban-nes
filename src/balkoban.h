// balkoban-nes - shared declarations
//
// Ported from the MSX version (balkoban/src/balkoban.h). The API is kept so
// menu.c / play.c port with few changes; coordinates are NES characters
// (32x30 name table, rows 0-1 and 28-29 are in the TV overscan).
#ifndef BALKOBAN_H
#define BALKOBAN_H

#include "nes.h"
#include "levels.h"
#include "gfx.h"

//=============================================================================
// SCREEN
//=============================================================================

#define SCR_W         32
#define SCR_H         30

// Background pattern layout (same as the MSX version)
//   0..27    game tiles, tile t = t*4 + quadrant (TL,TR,BL,BR)
//   32..95   font, ASCII 32..95, white
//   160..223 font, ASCII 32..95, yellow  (ASCII + 128)
//   224..255 double-size title letters
#define PAT_BLANK     0
#define PAT_HILITE    128
#define PAT_BIG       224

#define DONE_COLOR    (PAL_TEXT * 4 + 2)   // pal_buf slot of the done-crate body (= yellow text)

// Code banks at $8000: main() maps the module's bank before calling it
#define BANK_MENU     0     // menu.c
#define BANK_PLAY     2     // play.c
// BANK_STORY (4, story.c) is defined with the story declarations below

//=============================================================================
// MAP CELLS (must match tools/map2c.py and TILES in tools/gfx2nes.py)
//=============================================================================

#define TILE_EMPTY    0
#define TILE_WALL     1
#define TILE_BOX      2
#define TILE_GOAL     3
#define TILE_BOX_GOAL 4
#define TILE_FLOOR    5
#define TILE_WALL_TOP 6

#define MAX_W         16
#define MAX_H         11

#define DIR_RIGHT     0
#define DIR_LEFT      1
#define DIR_UP        2
#define DIR_DOWN      3

//=============================================================================
// video.c
//=============================================================================

void video_init(void);
void video_reload(void);                         // CHR, palettes (after a story scene)
void wait_frame(void);                           // MSX Halt(): first call after cls() turns the screen on
void cls(void);                                  // screen off, clear, hide sprites
void put_char(u8 x, u8 y, u8 pat);
void put_pats(u8 x, u8 y, const u8* pats, u8 n);  // raw pattern numbers
void vram_put(u16 addr, const u8* src, u8 n);    // any VRAM: direct if the screen is off, else NMI buffer
void print(u8 x, u8 y, const c8* str);           // white
void print_hi(u8 x, u8 y, const c8* str);        // yellow
void print_center(u8 y, const c8* str, bool hi);
void print_num(u8 x, u8 y, u16 val, u8 digits, bool hi);
void clear_row(u8 y);
void put_metatile(u8 x, u8 y, u8 tile);          // x, y even (16x16 colour areas)
void print_big(u8 x, u8 y, const c8* str);       // 2x2 letters; only right after cls()
void sprite_character(u8 c);                     // 0 = boy, 1 = girl
void sprite_player(u8 x, u8 y, u8 dir, u8 frame);
void sprite_hide(void);
void sprite_box(u8 x, u8 y);
void sprite_box_hide(void);
void sprite_penguin(u8 x, u8 y);
void sprite_penguin_hide(void);
void palette_set(u8 idx, u8 color);              // pal_buf index 0-31, NES colour
void palette_restore(u8 idx);
void floor_theme(u8 theme);

//=============================================================================
// ctrl.c - NES pad
//=============================================================================

#define BTN_UP     0x01
#define BTN_DOWN   0x02
#define BTN_LEFT   0x04
#define BTN_RIGHT  0x08
#define BTN_A      0x10   // play: undo   menus: confirm
#define BTN_B      0x20   // play: pause  menus: back
#define BTN_START  0x40   // play: pause  menus: confirm
#define BTN_SELECT 0x80   // play: hold to retry
#define BTN_DIRS   0x0F
#define BTN_OK     (BTN_A | BTN_START)
#define BTN_BACK   BTN_B

extern u8 g_held;
extern u8 g_pressed;
extern u8 g_released;

void ctrl_init(void);
void ctrl_update(void);
u8   ctrl_dir_repeat(void);
void ctrl_wait_release(void);

//=============================================================================
// sound.c (driver: src/nes/apu.s, runs in the NMI)
//=============================================================================

void sound_init(void);
void sound_play(u16 period, u8 vol, u8 dur);
void music_play(u8 song);
void music_stop(void);
bool music_playing(void);
u8   music_current(void);
#define SFX_CURSOR()  sound_play(100, 8, 2)
#define SFX_OK()      sound_play(60, 12, 6)
#define SFX_BUMP()    sound_play(400, 8, 4)

//=============================================================================
// progress.c
//=============================================================================

extern u8 g_unlocked;

void progress_init(void);
bool progress_is_cleared(u8 level);
void progress_set_cleared(u8 level);
bool progress_is_perfect(u8 level);
void progress_set_perfect(u8 level);
u8   progress_chapter_cleared(u8 chapter);
bool progress_try_unlock(u8 chapter);
i8   progress_find_password(const u8* pw);

// save.c (fixed bank): battery-backed progress in PRG-RAM
void save_load(void);
void save_write(void);
void save_erase(void);

//=============================================================================
// Screens
//=============================================================================

enum {
    STATE_TITLE,
    STATE_PASSWORD,
    STATE_SELECT,
    STATE_PLAY,
    STATE_MUSIC,
    STATE_STORY,
    STATE_GALLERY
};

extern u8 g_cur_chapter;
extern u8 g_cur_level;
extern u8 g_frame_count;
extern bool g_cheat;

u8 title_run(void);
u8 password_run(void);
u8 select_run(void);
u8 music_test_run(void);
u8 play_run(void);

// story.c (code bank BANK_STORY)
#define BANK_STORY     4
#define SCENE_PROLOGUE 0
#define SCENE_ENDING   12
extern u8 g_story_next;
void story_init(void);
bool story_seen(u8 scene);
void story_mark_seen(u8 last);
u8 story_run(void);
u8 gallery_run(void);

#endif
