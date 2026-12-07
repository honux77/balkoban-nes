// balkoban-nes - stage 1 data test
//
// Stage 0 screen (stripe + background colour) plus a bank check: copies the
// last level record, its solution and the start of the last song's bass part
// from their PRG banks into test_out (PRG-RAM). tools/test_data.py compares
// test_out with the generated data. Background turns green when done.
#include "nes.h"
#include "levels.h"
#include "solutions.h"
#include "music.h"

#pragma bss-name (push, "WRAMBSS")
u8 test_out[128];
#pragma bss-name (pop)

static const u8 s_tile_solid1[16] = {
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

static void data_test(void) {
    u16 off, n;
    const u8 last = LEVEL_COUNT - 1;
    bank_copy(LEVEL_BANK, &g_level_offsets[last], &off, 2);
    bank_copy(LEVEL_BANK, g_level_data + off, test_out, LEVEL_MAX_BYTES);
    bank_copy(SOL_BANK, &g_sol_offset[last], &off, 2);
    bank_copy(SOL_BANK, &g_sol_moves[last], &n, 2);
    bank_copy(SOL_BANK, g_sol_data + off, test_out + 96, 16);
    bank_copy(g_song_bank[SONG_COUNT - 1], g_song_chan[SONG_COUNT - 1][2], test_out + 112, 8);
    test_out[124] = (u8)n;
    test_out[125] = (u8)(n >> 8);
    test_out[126] = bank_a000;      // must be back to the startup bank (1)
    test_out[127] = 0xA5;           // done marker
}

void main(void) {
    u8 i;

    data_test();

    vram_fill(0x0000, 0, 0x2000);
    vram_fill(VRAM_NT0, 0, 0x1000);
    vram_write(16, s_tile_solid1, 16);
    vram_fill(VRAM_NT0 + 14 * 32, 1, 32);

    for (i = 0; i < 32; i++) pal_buf[i] = 0x0F;
    pal_buf[0] = 0x1A;                      // green: test ran
    pal_buf[1] = 0x30;
    pal_dirty = 1;
    ppu_on();

    while (1) ppu_wait_nmi();
}
