// balkoban-nes - placeholders until their stages: sound (5), story (6)
#include "balkoban.h"

//-----------------------------------------------------------------------------
// sound.c (stage 5)

#include "music.h"

static u8 s_song, s_start;

void sound_init(void)                        { s_song = 0xFF; }
void sound_play(u16 period, u8 vol, u8 dur)  { (void)period; (void)vol; (void)dur; }
void music_play(u8 song)                     { s_song = song; s_start = frame_count; }
void music_stop(void)                        { s_song = 0xFF; }
u8   music_current(void)                     { return s_song; }

// Jingles "end" after 90 frames so the clear sequence moves on
bool music_playing(void) {
    if ((s_song == SONG_CLEAR || s_song == SONG_PERFECT) && (u8)(frame_count - s_start) > 90)
        s_song = 0xFF;
    return s_song != 0xFF;
}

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
