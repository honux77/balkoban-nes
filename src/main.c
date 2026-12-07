// balkoban-nes - stage 0 boot test
//
// Clears CHR-RAM and the name tables, draws a stripe with a tile uploaded
// to CHR-RAM, and cycles the background colour once a second. Proves that
// the MMC3 setup, the cc65 runtime, the NMI and the palette upload work.
#include "nes.h"

static const u8 s_bg_cycle[] = { 0x01, 0x11, 0x21, 0x12, 0x02, 0x0C };

// Tile 1: solid colour 1 (plane 0 set, plane 1 clear)
static const u8 s_tile_solid1[16] = {
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

void main(void) {
    u8 i, step = 0, timer = 0;

    // CHR-RAM and the name tables are garbage at power-on
    vram_fill(0x0000, 0, 0x2000);
    vram_fill(VRAM_NT0, 0, 0x1000);
    vram_write(16, s_tile_solid1, 16);
    vram_fill(VRAM_NT0 + 14 * 32, 1, 32);   // row 14: tile 1

    for (i = 0; i < 32; i++) pal_buf[i] = 0x0F;
    pal_buf[0] = s_bg_cycle[0];
    pal_buf[1] = 0x30;                      // bg palette 0, colour 1 = white
    pal_dirty = 1;
    ppu_on();

    while (1) {
        ppu_wait_nmi();
        if (++timer == 60) {
            timer = 0;
            if (++step == sizeof(s_bg_cycle)) step = 0;
            pal_buf[0] = s_bg_cycle[step];
            pal_dirty = 1;
        }
    }
}
