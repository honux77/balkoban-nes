// balkoban-nes - battery save: progress kept in PRG-RAM $6000-$60FF
//
// The cart's 8 KB PRG-RAM is battery backed (iNES flag). Only this page
// holds the save; crt0 clears the rest of PRG-RAM at power on. A save is
// valid when the magic and both checksums match; otherwise the game starts
// fresh. The magic is written last, so a write cut short reads as no save.
#include "balkoban.h"

#define PROG_BYTES ((LEVEL_COUNT + 7) / 8)

extern u8 s_cleared[PROG_BYTES], s_perfect[PROG_BYTES];   // progress.c
extern u16 g_story_seen;                                  // story.c

typedef struct {
    u8  magic[4];
    u8  unlocked;
    u8  cleared[PROG_BYTES];
    u8  perfect[PROG_BYTES];
    u16 seen;
    u8  sum, xsum;
} SaveData;

#define SAVE_BODY (sizeof(SaveData) - 6)   // unlocked .. seen

#pragma bss-name (push, "SAVE")
SaveData g_save;
#pragma bss-name (pop)

static const u8 s_magic[4] = { 'B', 'K', 'S', '1' };

static u8 s_sum, s_xsum;

static void checksum(void) {
    const u8* p = &g_save.unlocked;
    u8 i;
    s_sum = 0x5A;
    s_xsum = 0xA5;
    for (i = 0; i < SAVE_BODY; i++) {
        s_sum += p[i];
        s_xsum ^= (u8)(p[i] + i);
    }
}

void save_load(void) {
    u8 i;
    for (i = 0; i < 4; i++)
        if (g_save.magic[i] != s_magic[i]) return;
    checksum();
    if (s_sum != g_save.sum || s_xsum != g_save.xsum) return;
    if (g_save.unlocked < 1 || g_save.unlocked > CHAPTER_COUNT) return;
    g_unlocked = g_save.unlocked;
    for (i = 0; i < PROG_BYTES; i++) {
        s_cleared[i] = g_save.cleared[i];
        s_perfect[i] = g_save.perfect[i];
    }
    g_story_seen = g_save.seen;
}

void save_write(void) {
    u8 i;
    g_save.magic[0] = 0;                 // invalid until the write is complete
    g_save.unlocked = g_unlocked;
    for (i = 0; i < PROG_BYTES; i++) {
        g_save.cleared[i] = s_cleared[i];
        g_save.perfect[i] = s_perfect[i];
    }
    g_save.seen = g_story_seen;
    checksum();
    g_save.sum = s_sum;
    g_save.xsum = s_xsum;
    for (i = 1; i < 4; i++) g_save.magic[i] = s_magic[i];
    g_save.magic[0] = s_magic[0];        // last: the save is valid from here
}

void save_erase(void) {
    u8* p = (u8*)&g_save;
    u8 i;
    for (i = 0; i < sizeof(SaveData); i++) p[i] = 0;
}
