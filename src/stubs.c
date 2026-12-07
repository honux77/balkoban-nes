// balkoban-nes - placeholders until their stages: sound (5), story (6)
#include "balkoban.h"

//-----------------------------------------------------------------------------
// sound.c (stage 5)

static u8 s_song;

void sound_init(void)                        { s_song = 0xFF; }
void sound_play(u16 period, u8 vol, u8 dur)  { (void)period; (void)vol; (void)dur; }
void music_play(u8 song)                     { s_song = song; }
void music_stop(void)                        { s_song = 0xFF; }
bool music_playing(void)                     { return s_song != 0xFF; }
u8   music_current(void)                     { return s_song; }

//-----------------------------------------------------------------------------
// story.c (stage 6): scenes are skipped but marked as seen

u8 g_story_next;
static u16 s_seen;

void story_init(void)           { s_seen = 0; g_story_next = 0xFF; }
bool story_seen(u8 scene)       { return (s_seen & (1u << scene)) != 0; }
void story_mark_seen(u8 last)   { s_seen |= (u16)((2u << last) - 1); }

u8 story_run(void) {
    if (g_story_next != 0xFF) story_mark_seen(g_story_next);
    g_story_next = 0xFF;
    return STATE_SELECT;
}

u8 gallery_run(void) { return STATE_TITLE; }
