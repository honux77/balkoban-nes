// balkoban-nes - play screen placeholder (stage 3 ports the MSX play.c)
//
// Draws the selected level so the tiles, palettes and 16x16 colour areas
// can be checked; B returns to the level select.
#include "balkoban.h"

static u8 s_rec[LEVEL_MAX_BYTES];

u8 play_run(void) {
    u16 off;
    u8 w, h, x, y, ox, oy, i = 0;
    const u8* cells;

    bank_copy(LEVEL_BANK, &g_level_offsets[g_cur_level], &off, 2);
    bank_copy(LEVEL_BANK, g_level_data + off, s_rec, LEVEL_MAX_BYTES);
    w = s_rec[0];
    h = s_rec[1];
    cells = s_rec + 5;
    ox = (u8)((16 - w) & 0xFE);           // even char column, centred
    oy = (u8)(2 + ((11 - h) & 0xFE));     // even char row inside rows 2-23

    cls();
    floor_theme(g_cur_chapter);
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++, i++) {
            u8 t = (i & 1) ? cells[i >> 1] >> 4 : cells[i >> 1] & 0x0F;
            put_metatile(ox + x * 2, oy + y * 2, t);
        }
    sprite_character(g_cur_level & 1);
    sprite_player((u8)((ox + s_rec[2] * 2) << 3), (u8)((oy + s_rec[3] * 2) << 3), DIR_DOWN, 1);
    print(1, 25, "LEVEL");
    print_num(7, 25, (u16)g_cur_level + 1, 2, true);
    print(22, 25, "B:BACK");

    while (1) {
        wait_frame();
        ctrl_update();
        if (g_pressed & BTN_BACK) return STATE_SELECT;
    }
}
