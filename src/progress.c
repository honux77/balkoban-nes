// balkoban-nes - progress (copied from the MSX version unchanged)
// balkoban - progress: cleared levels and open chapters (RAM only, see password)
#include "balkoban.h"

u8 g_unlocked;
u8 s_cleared[(LEVEL_COUNT + 7) / 8];        // not static: tools/test_play.py sets it
static u8 s_perfect[(LEVEL_COUNT + 7) / 8];   // cleared within PAR moves

void progress_init(void) {
    u8 i;
    for (i = 0; i < sizeof(s_cleared); i++) s_cleared[i] = s_perfect[i] = 0;
    g_unlocked = 1;
}

bool progress_is_cleared(u8 level) {
    return (s_cleared[level >> 3] & (1 << (level & 7))) != 0;
}

void progress_set_cleared(u8 level) {
    s_cleared[level >> 3] |= (u8)(1 << (level & 7));
}

bool progress_is_perfect(u8 level) {
    return (s_perfect[level >> 3] & (1 << (level & 7))) != 0;
}

void progress_set_perfect(u8 level) {
    s_perfect[level >> 3] |= (u8)(1 << (level & 7));
}

u8 progress_chapter_cleared(u8 chapter) {
    u8 i, n = 0;
    u8 start = g_chapter_start[chapter];
    for (i = 0; i < g_chapter_size[chapter]; i++)
        if (progress_is_cleared(start + i)) n++;
    return n;
}

bool progress_try_unlock(u8 chapter) {
    if (chapter + 1 != g_unlocked || g_unlocked >= CHAPTER_COUNT)
        return false;
    if (progress_chapter_cleared(chapter) < g_chapter_need[chapter])
        return false;
    g_unlocked++;
    return true;
}

i8 progress_find_password(const u8* pw) {
    u8 c, i;
    for (c = 1; c < CHAPTER_COUNT; c++) {
        for (i = 0; i < 4 && g_chapter_pw[c][i] == pw[i]; i++) {}
        if (i == 4) return (i8)c;
    }
    return -1;
}
