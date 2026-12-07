// balkoban-nes - title, password entry, chapter/level select, music test
//
// Ported from the MSX version (balkoban/src/menu.c). Changes: NES layout
// (30 rows, metatiles on even rows/columns for the 16x16 colour areas),
// pad button names in the help lines, Halt() -> wait_frame().
#include "balkoban.h"
#include "music.h"

// whole module in a $8000 code bank (see BANK_ in balkoban.h)
#pragma code-name (push, "BANK00")
#pragma rodata-name (push, "BANK00")

static const c8 s_pw_alpha[] = "BCDFGHJKLMNPQRSTVWXZ";   // matches tools/map2c.py
#define PW_ALPHA_LEN  20

//=============================================================================
// TITLE
//=============================================================================

// Small demo strip: the player pushes a box onto a goal, then it restarts
#define DEMO_X     8    // char x of first cell
#define DEMO_Y     10
#define DEMO_LEN   8
#define DEMO_GOAL  6    // cell index of the goal

static void demo_draw(u8 box) {
    u8 i, t;
    for (i = 0; i < DEMO_LEN; i++) {
        if (i == 0 || i == DEMO_LEN - 1) t = TILE_WALL;
        else if (i == box) t = (i == DEMO_GOAL) ? TILE_BOX_GOAL : TILE_BOX;
        else if (i == DEMO_GOAL) t = TILE_GOAL;
        else t = TILE_FLOOR;
        put_metatile(DEMO_X + i * 2, DEMO_Y, t);
    }
    sprite_player((u8)((DEMO_X + (box - 1) * 2) << 3), DEMO_Y * 8, DIR_RIGHT,
                  (box & 1) ? 0 : 2);
}

// STORY MODE is last so it can stay hidden until the hidden code is entered
enum { TITLE_START, TITLE_PASSWORD, TITLE_MUSIC, TITLE_ERASE, TITLE_STORY, TITLE_ITEMS };
static const c8* const s_title_items[TITLE_ITEMS] = { "START", "PASSWORD", "MUSIC TEST", "ERASE SAVE",
                                                       "STORY MODE" };
#define TITLE_MENU_X  12
#define TITLE_MENU_Y  12
#define PENGUIN_X     200   // pixels: right of the BALKOBAN logo (chars 8-23, rows 5-6)
#define PENGUIN_Y     40

// Hidden code typed on the title screen: up up down down left right left right
// (unlocks STORY MODE here and SOLVE in the pause menu until power off)
static const u8 s_code[8] = { BTN_UP, BTN_UP, BTN_DOWN, BTN_DOWN,
                              BTN_LEFT, BTN_RIGHT, BTN_LEFT, BTN_RIGHT };

// ERASE SAVE: asks first (B keeps the save), then wipes the battery
// save and this session's progress. The hidden code stays on.
static void erase_save(void) {
    u8 i;
    cls();
    print_center(10, "ERASE SAVE", true);
    print_center(13, "ALL CHAPTERS, CLEARED LEVELS", false);
    print_center(14, "AND STORY PROGRESS WILL BE", false);
    print_center(15, "LOST.", false);
    print_center(19, "A:ERASE   B:CANCEL", false);
    ctrl_wait_release();
    while (1) {
        wait_frame();
        ctrl_update();
        if (g_pressed & BTN_BACK) { SFX_CURSOR(); return; }
        if (g_pressed & BTN_OK) break;
    }
    save_erase();
    progress_init();
    story_init();
    SFX_OK();
    clear_row(19);
    print_center(19, "SAVE ERASED", true);
    for (i = 0; i < 60; i++) wait_frame();
}

u8 title_run(void) {
    u8 sel = 0, timer = 0, box = 2, i, code_pos = 0;
    u8 items = g_cheat ? TITLE_ITEMS : TITLE_STORY;
    bool redraw = true;

    cls();
    floor_theme(0);
    sprite_character(0);
    if (!music_playing()) music_play(SONG_TITLE);
    print_big(8, 5, "BALKOBAN");
    print(2, 22, "TILES  DANI MACCARI");
    print(2, 23, "CHARA  ROUTE1RODENT (CC-BY-SA)");
    print(2, 24, "LEVELS JORDI DOMENECH ET AL.");
    print_center(26, "2026 HONUX", false);
    demo_draw(box);
    if (g_cheat) sprite_penguin(PENGUIN_X, PENGUIN_Y);

    while (1) {
        if (redraw) {
            for (i = 0; i < items; i++) {
                u8 y = TITLE_MENU_Y + i * 2;
                put_char(TITLE_MENU_X - 2, y, sel == i ? (u8)('>' + PAT_HILITE) : ' ');
                if (sel == i) print_hi(TITLE_MENU_X, y, s_title_items[i]);
                else          print(TITLE_MENU_X, y, s_title_items[i]);
            }
            redraw = false;
        }
        wait_frame();
        ctrl_update();

        if (++timer == 30) {   // advance the demo every half second
            timer = 0;
            if (++box > DEMO_GOAL) {
                box = (box > DEMO_GOAL + 2) ? 2 : box;   // linger on the goal
                if (box == 2) demo_draw(box);
            } else {
                demo_draw(box);
            }
        }

        if (g_pressed & BTN_DIRS) {
            u8 d = g_pressed & BTN_DIRS;
            if (d == s_code[code_pos]) code_pos++;
            else code_pos = (d == s_code[0]) ? 1 : 0;
            if (code_pos == 8) {
                code_pos = 0;
                if (!g_cheat) {
                    g_cheat = true;
                    items = TITLE_ITEMS;
                    redraw = true;
                    sound_play(30, 15, 30);      // a high "ding"
                    sprite_penguin(PENGUIN_X, PENGUIN_Y);
                }
            }
        }
        if ((g_pressed & BTN_UP) && sel > 0)               { sel--; redraw = true; SFX_CURSOR(); }
        if ((g_pressed & BTN_DOWN) && sel < items - 1) { sel++; redraw = true; SFX_CURSOR(); }
        if (g_pressed & BTN_OK) {
            SFX_OK();
            if (sel == TITLE_PASSWORD) return STATE_PASSWORD;
            if (sel == TITLE_MUSIC)    return STATE_MUSIC;
            if (sel == TITLE_STORY)    return STATE_GALLERY;
            if (sel == TITLE_ERASE)    { erase_save(); return STATE_TITLE; }
            g_cur_chapter = g_unlocked - 1;
            g_cur_level = 0xFF;   // let select pick a level
            if (!story_seen(SCENE_PROLOGUE)) {
                g_story_next = SCENE_PROLOGUE;
                return STATE_STORY;
            }
            return STATE_SELECT;
        }
    }
}

//=============================================================================
// PASSWORD
//=============================================================================

#define PW_X   12
#define PW_Y   13

u8 password_run(void) {
    u8 idx[4] = { 0, 0, 0, 0 };
    u8 pw[4];
    u8 pos = 0, i;
    bool redraw = true;

    cls();
    print_center(9, "ENTER PASSWORD", true);
    print_center(20, "UP/DOWN:LETTER  A:OK", false);
    print_center(21, "B:BACK", false);

    while (1) {
        if (redraw) {
            for (i = 0; i < 4; i++) {
                u8 c = (u8)s_pw_alpha[idx[i]];
                put_char(PW_X + i * 2, PW_Y, i == pos ? (u8)(c + PAT_HILITE) : c);
                put_char(PW_X + i * 2, PW_Y + 1, i == pos ? (u8)('^' + PAT_HILITE) : ' ');
            }
            redraw = false;
        }
        wait_frame();
        ctrl_update();

        if (g_pressed & BTN_UP)   { idx[pos] = (idx[pos] + 1) % PW_ALPHA_LEN; redraw = true; SFX_CURSOR(); }
        if (g_pressed & BTN_DOWN) { idx[pos] = (idx[pos] + PW_ALPHA_LEN - 1) % PW_ALPHA_LEN; redraw = true; SFX_CURSOR(); }
        if ((g_pressed & BTN_LEFT) && pos > 0)  { pos--; redraw = true; SFX_CURSOR(); }
        if ((g_pressed & BTN_RIGHT) && pos < 3) { pos++; redraw = true; SFX_CURSOR(); }
        if (g_pressed & BTN_BACK) return STATE_TITLE;

        if (g_pressed & BTN_OK) {
            i8 c;
            for (i = 0; i < 4; i++) pw[i] = (u8)s_pw_alpha[idx[i]];
            c = progress_find_password(pw);
            clear_row(17);
            if (c < 0) {
                SFX_BUMP();
                print_center(17, "WRONG PASSWORD", false);
            } else {
                SFX_OK();
                if (g_unlocked < (u8)c + 1) g_unlocked = (u8)c + 1;
                g_cur_chapter = (u8)c;
                g_cur_level = 0xFF;
                story_mark_seen((u8)c);   // prologue + interludes 1..c are behind us
                save_write();
                print(10, 17, "CHAPTER");
                print_num(18, 17, (u16)c + 1, 2, true);
                print(21, 17, "OK!");
                for (i = 0; i < 60; i++) wait_frame();
                return STATE_SELECT;
            }
        }
    }
}

//=============================================================================
// LEVEL SELECT
//=============================================================================

#define GRID_COLS   5
#define GRID_X      6    // char x of first icon (even: 16x16 colour areas)
#define GRID_DX     4
#define GRID_Y      8
#define GRID_DY     6

static u8 s_sel;   // cursor index within the chapter

static void select_draw_slot(u8 i, bool cursor) {
    u8 x = GRID_X + (i % GRID_COLS) * GRID_DX;
    u8 y = GRID_Y + (i / GRID_COLS) * GRID_DY;
    u8 lv = g_chapter_start[g_cur_chapter] + i;
    put_metatile(x, y, progress_is_cleared(lv) ? TILE_BOX_GOAL : TILE_BOX);
    print_num(x, y + 2, (u16)i + 1, 2, cursor);
    put_char(x + 2, y + 2, progress_is_perfect(lv) ? (u8)('*' + PAT_HILITE) : ' ');
    if (cursor) {
        sprite_character(lv & 1);      // who plays this stage
        sprite_player((u8)((x - 2) << 3), (u8)(y << 3), DIR_RIGHT, 1);
    }
}

static void select_draw_chapter(void) {
    u8 i, size = g_chapter_size[g_cur_chapter];
    u8 cleared = progress_chapter_cleared(g_cur_chapter);
    cls();

    print(11, 3, "CHAPTER");
    print_num(19, 3, (u16)g_cur_chapter + 1, 2, true);
    if (g_cur_chapter > 0)            print_hi(8, 3, "<");
    if (g_cur_chapter + 1 < g_unlocked) print_hi(23, 3, ">");
    print_center(4, g_chapter_name[g_cur_chapter], false);

    for (i = 0; i < size; i++)
        select_draw_slot(i, i == s_sel);

    print(8, 20, "CLEARED");
    print_num(16, 20, cleared, 2, true);
    put_char(18, 20, '/');
    print_num(19, 20, size, 2, false);
    if (g_cur_chapter + 1 == g_unlocked && g_cur_chapter + 1 < CHAPTER_COUNT) {
        print(4, 21, "CLEAR");
        print_num(10, 21, g_chapter_need[g_cur_chapter], 2, true);
        print(13, 21, "TO OPEN CHAPTER");
        print_num(29, 21, (u16)g_cur_chapter + 2, 2, false);
    }
    if (g_cur_chapter > 0) {
        c8 pw[5];
        for (i = 0; i < 4; i++) pw[i] = (c8)g_chapter_pw[g_cur_chapter][i];
        pw[4] = 0;
        print(10, 22, "PASSWORD");
        print_hi(19, 22, pw);
    }
    print_center(25, "A:PLAY  B:TITLE", false);
}

static u8 first_uncleared(void) {
    u8 i;
    for (i = 0; i < g_chapter_size[g_cur_chapter]; i++)
        if (!progress_is_cleared(g_chapter_start[g_cur_chapter] + i)) return i;
    return 0;
}

static void change_chapter(u8 ch) {
    g_cur_chapter = ch;
    if (s_sel >= g_chapter_size[ch]) s_sel = g_chapter_size[ch] - 1;
    select_draw_chapter();
    SFX_CURSOR();
}

u8 select_run(void) {
    u8 size;
    u8 start = g_chapter_start[g_cur_chapter];

    if (g_cur_level >= start && g_cur_level < start + g_chapter_size[g_cur_chapter])
        s_sel = g_cur_level - start;
    else
        s_sel = first_uncleared();
    select_draw_chapter();
    music_play(SONG_SELECT);
    ctrl_wait_release();

    while (1) {
        u8 old = s_sel;
        wait_frame();
        ctrl_update();
        size = g_chapter_size[g_cur_chapter];

        if (g_pressed & BTN_LEFT) {
            if (s_sel % GRID_COLS) s_sel--;
            else if (g_cur_chapter > 0) { change_chapter(g_cur_chapter - 1); continue; }
        }
        if (g_pressed & BTN_RIGHT) {
            if (s_sel % GRID_COLS < GRID_COLS - 1 && s_sel + 1 < size) s_sel++;
            else if (g_cur_chapter + 1 < g_unlocked) { change_chapter(g_cur_chapter + 1); continue; }
            else SFX_BUMP();
        }
        if ((g_pressed & BTN_UP) && s_sel >= GRID_COLS) s_sel -= GRID_COLS;
        if (g_pressed & BTN_DOWN) {
            if (s_sel + GRID_COLS < size) s_sel += GRID_COLS;
            else if (s_sel / GRID_COLS < (size - 1) / GRID_COLS) s_sel = size - 1;
        }

        if (s_sel != old) {
            select_draw_slot(old, false);
            select_draw_slot(s_sel, true);
            SFX_CURSOR();
        }
        if (g_pressed & BTN_OK) {
            SFX_OK();
            g_cur_level = g_chapter_start[g_cur_chapter] + s_sel;
            return STATE_PLAY;
        }
        if (g_pressed & BTN_BACK) return STATE_TITLE;
    }
}

//=============================================================================
// MUSIC TEST
//=============================================================================

#define MT_X  9
#define MT_Y  6

u8 music_test_run(void) {
    u8 sel = 0, playing = 0xFF, i;
    bool redraw = true;

    cls();
    music_stop();
    sprite_character(0);
    print_center(3, "MUSIC TEST", true);
    print_center(23, "A:PLAY/STOP", false);
    print_center(24, "B:BACK", false);
    sprite_player(MT_X * 8 - 24, MT_Y * 8 - 4, DIR_DOWN, 1);

    while (1) {
        if (playing != 0xFF && !music_playing()) {   // a jingle finished
            playing = 0xFF;
            redraw = true;
        }
        if (redraw) {
            for (i = 0; i < SONG_COUNT; i++) {
                u8 y = MT_Y + i;
                clear_row(y);
                put_char(MT_X - 1, y, sel == i ? (u8)('>' + PAT_HILITE) : ' ');
                print_num(MT_X + 1, y, (u16)i + 1, 2, sel == i);
                if (sel == i) print_hi(MT_X + 4, y, g_song_name[i]);
                else          print(MT_X + 4, y, g_song_name[i]);
                if (playing == i) print_hi(MT_X + 4 + 14, y, "<<");
            }
            redraw = false;
        }
        wait_frame();
        ctrl_update();

        // the player bobs to the beat while something plays
        sprite_player(MT_X * 8 - 24, (u8)(MT_Y * 8 + sel * 8 - 4 -
                      ((playing != 0xFF && (g_frame_count & 8)) ? 2 : 0)),
                      DIR_RIGHT, (playing != 0xFF && (g_frame_count & 16)) ? 0 : 1);
        g_frame_count++;

        if ((g_pressed & BTN_UP) && sel > 0)              { sel--; redraw = true; }
        if ((g_pressed & BTN_DOWN) && sel < SONG_COUNT - 1) { sel++; redraw = true; }
        if (g_pressed & BTN_A) {                       // A toggles play / stop
            if (playing == sel) { music_stop(); playing = 0xFF; }
            else                { music_play(sel); playing = sel; }
            redraw = true;
        }
        if (g_pressed & BTN_B) {
            music_play(SONG_TITLE);
            return STATE_TITLE;
        }
    }
}
