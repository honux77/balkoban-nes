// balkoban-nes - play field: level load, moves, undo, pause menu, clear sequence
//
// Ported from the MSX version (balkoban/src/play.c); the game logic is
// unchanged. NES changes: level/solution data copied from their PRG banks,
// undo history in PRG-RAM, map placed on even rows/columns (16x16 colour
// areas), status rows 26-27, pad controls (A undo, Start/B pause, A+B or
// Select held = retry), clear flash on the text palette.
#include "balkoban.h"
#include "music.h"
#include "solutions.h"

// whole module in a $8000 code bank (see BANK_ in balkoban.h)
#pragma code-name (push, "BANK02")
#pragma rodata-name (push, "BANK02")

#define STATUS_ROW    26    // two text rows under the map area (rows 4-25)
#define MAP_TOP       4
#define NOTE_ROW      2

#define UNDO_MAX      250
#define IDLE_FRAMES   10    // walk pose -> standing pose

typedef struct {
    u8 px, py;    // player position before move
    i8 bx, by;    // box position before push (-1 = no push)
    i8 bc_delta;  // change to s_boxes this move
} UndoEntry;

static u8  s_map[MAX_H][MAX_W];
static u8  s_map_w, s_map_h;
static u8  s_off_x, s_off_y;   // map origin in 8x8 char cells
u8  s_px, s_py;                // not static: tools/test_play.py reads them
u8  s_boxes;                   // boxes not on a goal (read by tests)
u16 s_moves;
#pragma bss-name (push, "WRAMBSS")
static UndoEntry s_undo[UNDO_MAX];  // 1250 bytes: PRG-RAM
static u8 s_sol_buf[SOL_MAX_BYTES]; // packed solution, 2 bits per move
static u8 s_rec[LEVEL_MAX_BYTES];   // level record copied from LEVEL_BANK
#pragma bss-name (pop)
static u8  s_undo_count;

static u8  s_dir;              // DIR_xxx
static u8  s_frame;            // 0..2 (1 = standing)
static u8  s_step;             // alternates walk frame 0/2
static u8  s_idle;


static void wait_frames(u8 n) {
    while (n--) wait_frame();
}

// Copy one level's packed solution from SOL_BANK; returns the move count
static u16 solution_load(u8 level) {
    u16 n, off;
    bank_copy(SOL_BANK, &g_sol_moves[level], &n, 2);
    bank_copy(SOL_BANK, &g_sol_offset[level], &off, 2);
    if (n) bank_copy(SOL_BANK, g_sol_data + off, s_sol_buf, (n + 3) >> 2);
    return n;
}

//=============================================================================
// LEVEL / DISPLAY
//=============================================================================

static void load_level(u8 idx) {
    const u8* src = s_rec;
    u8 x, y, val = 0;
    bool hi = false;
    u16 off;

    bank_copy(LEVEL_BANK, &g_level_offsets[idx], &off, 2);
    bank_copy(LEVEL_BANK, g_level_data + off, s_rec, LEVEL_MAX_BYTES);

    s_map_w = *src++;
    s_map_h = *src++;
    s_px    = *src++;
    s_py    = *src++;
    s_boxes = *src++;
    // centred, rounded down to even (16x16 colour areas)
    s_off_x = (u8)((MAX_W - s_map_w) & 0xFE);
    s_off_y = (u8)(MAP_TOP + ((MAX_H - s_map_h) & 0xFE));
    s_moves = 0;
    s_undo_count = 0;
    s_dir   = DIR_DOWN;
    s_frame = 1;
    s_step  = 0;
    s_idle  = 0;

    // Cells are one continuous nibble stream (low nibble first) that does
    // NOT restart at row boundaries, so odd-width rows share a byte.
    for (y = 0; y < s_map_h; y++) {
        for (x = 0; x < s_map_w; x++) {
            if (hi) {
                s_map[y][x] = val >> 4;
            } else {
                val = *src++;
                s_map[y][x] = val & 0x0F;
            }
            hi = !hi;
        }
    }
}

static void draw_cell(u8 cx, u8 cy) {
    put_metatile(s_off_x + cx * 2, s_off_y + cy * 2, s_map[cy][cx]);
}

static void draw_player(void) {
    sprite_player((u8)((s_off_x + s_px * 2) << 3), (u8)((s_off_y + s_py * 2) << 3), s_dir, s_frame);
}

// Status row: "01-03 MOVES 0012 PAR 0034 **"
static void draw_moves(void) {
    u16 par = g_level_par[g_cur_level];
    print_num(13, STATUS_ROW, s_moves, 4, par && s_moves > par);   // yellow once over par
    // (PAR itself is drawn once by draw_status)
}

static void draw_status(void) {
    u16 par = g_level_par[g_cur_level];
    clear_row(STATUS_ROW);
    clear_row(STATUS_ROW + 1);
    print_num(1, STATUS_ROW, (u16)g_cur_chapter + 1, 2, true);
    put_char(3, STATUS_ROW, (u8)('-' + PAT_HILITE));
    print_num(4, STATUS_ROW, (u16)(g_cur_level - g_chapter_start[g_cur_chapter] + 1), 2, true);
    print(7, STATUS_ROW, "MOVES");
    draw_moves();
    if (par) {
        print(18, STATUS_ROW, "PAR");
        print_num(22, STATUS_ROW, par, 4, false);
    }
    if (progress_is_perfect(g_cur_level))      print_hi(27, STATUS_ROW, "**");
    else if (progress_is_cleared(g_cur_level)) print_hi(27, STATUS_ROW, "*");
    print(1, STATUS_ROW + 1, "A:UNDO  START:MENU  SEL:RETRY");
}

// The four puzzle tunes take turns, one per stage
static const u8 s_stage_songs[4] = { SONG_PUZZLE1, SONG_PUZZLE2, SONG_PUZZLE3, SONG_PUZZLE4 };

static u8 stage_song(void) {
    return s_stage_songs[g_cur_level & 3];
}

static void start_level(void) {
    u8 x, y;
    if (music_current() != stage_song() || !music_playing())
        music_play(stage_song());   // retry keeps the tune running
    floor_theme(g_cur_chapter);
    load_level(g_cur_level);
    cls();
    sprite_character(g_cur_level & 1);   // the two heroes take turns
    for (y = 0; y < s_map_h; y++)
        for (x = 0; x < s_map_w; x++)
            draw_cell(x, y);
    draw_status();
    if (g_level_note[g_cur_level])
        print_center(NOTE_ROW, g_level_note[g_cur_level], true);
    draw_player();
}

//=============================================================================
// MOVES
//=============================================================================

static void push_undo(i8 bx, i8 by, i8 bc_delta) {
    UndoEntry* e;
    if (s_undo_count >= UNDO_MAX) {   // drop the oldest entry
        u8 i;
        for (i = 1; i < UNDO_MAX; i++) s_undo[i - 1] = s_undo[i];
        s_undo_count--;
    }
    e = &s_undo[s_undo_count++];
    e->px = s_px; e->py = s_py;
    e->bx = bx;   e->by = by;
    e->bc_delta = bc_delta;
}

static u8 s_slide_px = 4;  // pixels per frame while gliding (4 = 4 frames per cell)
#define CELL_X(cx)    ((u8)((s_off_x + (cx) * 2) << 3))
#define CELL_Y(cy)    ((u8)((s_off_y + (cy) * 2) << 3))

// Glide the player (and a pushed crate drawn as a sprite) one cell
static void slide(i8 dx, i8 dy, bool box) {
    u8 i, x = CELL_X(s_px), y = CELL_Y(s_py);
    if (box) sprite_box((u8)(x + dx * 16), (u8)(y + dy * 16));
    for (i = s_slide_px; i <= 16; i += s_slide_px) {
        i8 o = (i8)i;
        u8 px = (u8)(x + dx * o), py = (u8)(y + dy * o);
        wait_frame();
        sprite_player(px, py, s_dir, s_frame);
        if (box) sprite_box((u8)(px + dx * 16), (u8)(py + dy * 16));
    }
}

static bool try_move(i8 dx, i8 dy) {
    i8 nx = (i8)s_px + dx, ny = (i8)s_py + dy;
    i8 bx, by, bc_delta = 0;
    u8 dest, bdest;

    if (nx < 0 || nx >= (i8)s_map_w || ny < 0 || ny >= (i8)s_map_h)
        return false;
    dest = s_map[ny][nx];

    if (dest == TILE_FLOOR || dest == TILE_GOAL) {
        push_undo(-1, -1, 0);
        s_step ^= 2;
        s_frame = s_step;                   // walk pose 0 / 2
        sound_play(80, 6, 3);
        slide(dx, dy, false);
        s_px = (u8)nx; s_py = (u8)ny;
        s_moves++;
        return true;
    }
    if (dest != TILE_BOX && dest != TILE_BOX_GOAL)
        return false;   // wall / outside

    bx = nx + dx; by = ny + dy;
    if (bx < 0 || bx >= (i8)s_map_w || by < 0 || by >= (i8)s_map_h)
        return false;
    bdest = s_map[by][bx];
    if (bdest != TILE_FLOOR && bdest != TILE_GOAL)
        return false;

    if (dest == TILE_BOX_GOAL) bc_delta++;   // box leaves a goal
    if (bdest == TILE_GOAL)    bc_delta--;   // box reaches a goal
    push_undo(nx, ny, bc_delta);
    s_step ^= 2;
    s_frame = s_step;
    sound_play(200, 10, 5);

    // lift the crate off the map, glide it as a sprite, then put it down
    s_map[ny][nx] = (dest == TILE_BOX_GOAL) ? TILE_GOAL : TILE_FLOOR;
    draw_cell((u8)nx, (u8)ny);
    slide(dx, dy, true);
    s_map[by][bx] = (bdest == TILE_GOAL) ? TILE_BOX_GOAL : TILE_BOX;
    draw_cell((u8)bx, (u8)by);
    sprite_box_hide();

    s_boxes = (u8)((i8)s_boxes + bc_delta);
    s_px = (u8)nx; s_py = (u8)ny;
    s_moves++;
    if (bdest == TILE_GOAL) sound_play(40, 15, 10);   // "clunk" on the goal
    return true;
}

static void undo_move(void) {
    UndoEntry* e;
    if (!s_undo_count) { SFX_BUMP(); return; }
    e = &s_undo[--s_undo_count];

    if (e->bx >= 0) {
        u8 bx2 = (u8)(e->bx + ((i8)s_px - (i8)e->px));   // where the box is now
        u8 by2 = (u8)(e->by + ((i8)s_py - (i8)e->py));
        s_map[e->by][e->bx] = (s_map[e->by][e->bx] == TILE_GOAL) ? TILE_BOX_GOAL : TILE_BOX;
        s_map[by2][bx2]     = (s_map[by2][bx2] == TILE_BOX_GOAL) ? TILE_GOAL : TILE_FLOOR;
        draw_cell((u8)e->bx, (u8)e->by);
        draw_cell(bx2, by2);
        s_boxes = (u8)((i8)s_boxes - e->bc_delta);
    }
    s_px = e->px; s_py = e->py;
    if (s_moves) s_moves--;
    sound_play(120, 5, 3);
}

//=============================================================================
// PAUSE MENU (drawn over the status rows)
//=============================================================================

enum { PAUSE_CONTINUE, PAUSE_RETRY, PAUSE_LEVELS, PAUSE_SOLVE, PAUSE_COUNT };
static const c8* const s_pause_items[PAUSE_COUNT] = { "CONTINUE", "RETRY", "LEVELS", "SOLVE" };
static const u8 s_pause_x[PAUSE_COUNT] = { 2, 12, 19, 26 };

static u8 pause_menu(void) {
    u8 sel = PAUSE_CONTINUE, i;
    u8 items = g_cheat ? PAUSE_COUNT : PAUSE_SOLVE;
    bool redraw = true;
    ctrl_wait_release();
    clear_row(STATUS_ROW);
    clear_row(STATUS_ROW + 1);
    while (1) {
        if (redraw) {
            for (i = 0; i < items; i++) {
                put_char(s_pause_x[i] - 1, STATUS_ROW, i == sel ? (u8)('>' + PAT_HILITE) : ' ');
                if (i == sel) print_hi(s_pause_x[i], STATUS_ROW, s_pause_items[i]);
                else          print(s_pause_x[i], STATUS_ROW, s_pause_items[i]);
            }
            redraw = false;
        }
        wait_frame();
        ctrl_update();
        if ((g_pressed & BTN_LEFT) && sel > 0)         { sel--; redraw = true; SFX_CURSOR(); }
        if ((g_pressed & BTN_RIGHT) && sel < items - 1) { sel++; redraw = true; SFX_CURSOR(); }
        if (g_pressed & BTN_OK)   { SFX_OK(); break; }
        if (g_pressed & BTN_BACK) { sel = PAUSE_CONTINUE; break; }
    }
    ctrl_wait_release();
    draw_status();
    return sel;
}

//=============================================================================
// CLEAR SEQUENCE
//=============================================================================

// Jingle with the done crates flashing and the player hopping
static void celebrate(u8 song) {
    u8 t = 0;
    music_play(song);
    while (music_playing()) {
        bool up = (t & 8) != 0;
        wait_frame();
        if ((t & 7) == 0) {                 // done crates (and yellow text) flash white
            if (up) palette_set(DONE_COLOR, 0x30);
            else    palette_restore(DONE_COLOR);
        }
        sprite_player(CELL_X(s_px), (u8)(CELL_Y(s_py) - (up ? 4 : 0)), DIR_DOWN, up ? 0 : 1);
        t++;
    }
    palette_restore(DONE_COLOR);
    sprite_player(CELL_X(s_px), CELL_Y(s_py), DIR_DOWN, 1);
}

// Next uncleared level in this chapter after the current one; 0xFF if none
static u8 next_uncleared(void) {
    u8 start = g_chapter_start[g_cur_chapter];
    u8 size  = g_chapter_size[g_cur_chapter];
    u8 i, idx = g_cur_level - start;
    for (i = 1; i < size; i++) {
        u8 lv = start + (u8)((idx + i) % size);
        if (!progress_is_cleared(lv)) return lv;
    }
    return 0xFF;
}

// Returns true to keep playing (next level loaded), false to go to the menu
static bool level_cleared(void) {
    u8 next;
    u16 par = g_level_par[g_cur_level];
    bool perfect = par && s_moves <= par;
    music_stop();
    wait_frames(12);
    progress_set_cleared(g_cur_level);
    if (perfect) progress_set_perfect(g_cur_level);
    save_write();

    clear_row(STATUS_ROW);
    clear_row(STATUS_ROW + 1);
    print_center(STATUS_ROW, perfect ? "PERFECT!" : "STAGE CLEAR!", true);
    if (!perfect && par)
        print_center(STATUS_ROW + 1, "TRY FOR PAR WITH RETRY", false);
    celebrate(perfect ? SONG_PERFECT : SONG_CLEAR);

    if (g_cur_chapter == CHAPTER_COUNT - 1 && !story_seen(SCENE_ENDING) &&
        progress_chapter_cleared(g_cur_chapter) >= g_chapter_need[g_cur_chapter]) {
        g_story_next = SCENE_ENDING;
        return false;
    }
    if (progress_try_unlock(g_cur_chapter)) {
        u8 pw[5], i;
        save_write();
        for (i = 0; i < 4; i++) pw[i] = g_chapter_pw[g_cur_chapter + 1][i];
        pw[4] = 0;
        clear_row(STATUS_ROW);
        clear_row(STATUS_ROW + 1);      // "TRY FOR PAR WITH RETRY" is still there
        print(2, STATUS_ROW, "CHAPTER");
        print_num(10, STATUS_ROW, (u16)g_cur_chapter + 2, 2, false);
        print(13, STATUS_ROW, "OPEN!  PW");
        print_hi(23, STATUS_ROW, (const c8*)pw);
        print_center(STATUS_ROW + 1, "PRESS A", false);
        ctrl_wait_release();
        music_play(SONG_SELECT);
        do { wait_frame(); ctrl_update(); } while (!(g_pressed & BTN_OK));
        ctrl_wait_release();
        if (!story_seen(g_cur_chapter + 1))   // interlude after chapter N = scene N
            g_story_next = g_cur_chapter + 1;
        return false;   // back to level select to show the new chapter
    }
    wait_frames(40);

    next = next_uncleared();
    if (next == 0xFF) return false;   // chapter done
    g_cur_level = next;
    start_level();
    return true;
}

//=============================================================================
// MAIN LOOP
//=============================================================================

//=============================================================================
// HIDDEN AUTO-SOLVE
//=============================================================================

// Replays the stored solution from the start position. Any button stops it
// and hands control back where it stopped. Auto-solved levels never count
// as cleared.
static void auto_solve(void) {
    u16 n = solution_load(g_cur_level), i;
    if (!n) {
        clear_row(STATUS_ROW + 1);
        print_center(STATUS_ROW + 1, "NO SOLUTION STORED", true);
        wait_frames(90);
        draw_status();
        return;
    }
    start_level();
    clear_row(STATUS_ROW + 1);
    print(1, STATUS_ROW + 1, "AUTO SOLVE  ANY BUTTON:STOP");
    ctrl_wait_release();
    for (i = 0; i < n; i++) {
        u8 d = (s_sol_buf[i >> 2] >> ((i & 3) << 1)) & 3;
        i8 dx = 0, dy = 0;
        switch (d) {
        case 0:  dy = -1; s_dir = DIR_UP;    break;
        case 1:  dx =  1; s_dir = DIR_RIGHT; break;
        case 2:  dy =  1; s_dir = DIR_DOWN;  break;
        default: dx = -1; s_dir = DIR_LEFT;  break;
        }
        try_move(dx, dy);
        draw_player();
        draw_moves();
        ctrl_update();
        if (g_pressed) break;
        wait_frame();
    }
    s_frame = 1;
    draw_player();
    if (!s_boxes) {
        clear_row(STATUS_ROW + 1);
        print_center(STATUS_ROW + 1, "SOLVED! NOW YOUR TURN", true);
        wait_frames(120);
        start_level();                                // not counted as a clear
    } else {
        draw_status();
    }
    ctrl_wait_release();
}

#define UNDO_DELAY    18   // hold A this long before undo repeats
#define UNDO_REPEAT   4    // then one undo every N frames
#define RETRY_HOLD    60   // frames of A+B (or Select) to retry
#define GAUGE_X       11   // retry gauge on the hint row
#define GAUGE_LEN     10

// Drawn every 4 frames while held: one VRAM write for the gauge, the label
// only on the first call (per-character writes would overflow the NMI buffer)
static void draw_retry_gauge(u8 t) {
    u8 pats[GAUGE_LEN + 2], i, fill = (u8)((u16)t * GAUGE_LEN / RETRY_HOLD);
    if (t <= 4) {
        clear_row(STATUS_ROW + 1);
        print_hi(1, STATUS_ROW + 1, "RETRY");
    }
    pats[0] = '[';
    for (i = 0; i < GAUGE_LEN; i++)
        pats[1 + i] = i < fill ? (u8)('#' + PAT_HILITE) : '.';
    pats[GAUGE_LEN + 1] = ']';
    put_pats(GAUGE_X - 1, STATUS_ROW + 1, pats, GAUGE_LEN + 2);
}

static void do_undo(void) {
    undo_move();
    draw_player();
    draw_moves();
}

u8 play_run(void) {
    u8 undo_timer = 0;     // auto-repeat for a held A
    u8 retry_hold = 0;     // frames A+B held together
    bool b_combo = false;  // B was part of an A+B hold: don't open the menu

    start_level();
    ctrl_wait_release();

    while (1) {
        u8 dir;
        wait_frame();
        ctrl_update();

        // --- A+B or Select held: retry gauge (takes priority over everything else) ---
        if ((g_held & (BTN_A | BTN_B)) == (BTN_A | BTN_B) || (g_held & BTN_SELECT)) {
            if (g_held & BTN_B) b_combo = true;
            if (++retry_hold >= RETRY_HOLD) {
                retry_hold = 0;
                SFX_OK();
                start_level();
                ctrl_wait_release();
                b_combo = false;
                continue;
            }
            if ((retry_hold & 3) == 0) draw_retry_gauge(retry_hold);
            continue;
        }
        if (retry_hold) {              // released early: restore the hint row
            retry_hold = 0;
            draw_status();
        }

        dir = ctrl_dir_repeat();
        if (dir) {
            i8 dx = 0, dy = 0;
            if (dir & BTN_RIGHT)     { dx =  1; s_dir = DIR_RIGHT; }
            else if (dir & BTN_LEFT) { dx = -1; s_dir = DIR_LEFT; }
            else if (dir & BTN_UP)   { dy = -1; s_dir = DIR_UP; }
            else                     { dy =  1; s_dir = DIR_DOWN; }

            if (try_move(dx, dy)) {
                s_idle  = IDLE_FRAMES;
                draw_player();
                draw_moves();
                if (!s_boxes) {
                    if (!level_cleared())
                        return g_story_next != 0xFF ? STATE_STORY : STATE_SELECT;
                    continue;
                }
            } else {
                draw_player();   // turn to face the wall/box anyway
            }
        }

        if (s_idle && !--s_idle) {
            s_frame = 1;
            draw_player();
        }

        // --- undo: A, repeating while held ---
        if (g_pressed & BTN_A) {
            do_undo();
            undo_timer = UNDO_DELAY;
        } else if (g_held & BTN_A) {
            if (undo_timer) undo_timer--;
            else { do_undo(); undo_timer = UNDO_REPEAT; }
        }

        // --- pause menu: Start, or B *release* so A+B can be told apart ---
        if (g_held & BTN_B) {
            if (g_held & BTN_A) b_combo = true;
        } else if (b_combo) {
            b_combo = false;
        } else if ((g_released & BTN_B) || (g_pressed & BTN_START)) {
            switch (pause_menu()) {
            case PAUSE_RETRY:  start_level(); break;
            case PAUSE_LEVELS: return STATE_SELECT;
            case PAUSE_SOLVE:  auto_solve(); break;
            default: break;
            }
        }
    }
}
