// balkoban-nes - sound API (main code side); the driver is src/nes/apu.s
//
// Same API as the MSX sound.c. Requests are single-byte writes, the last
// one commits, so the NMI never sees half a request.
#include "balkoban.h"

extern volatile u8  snd_song_req;   // 0xFF none, 0xFE stop, else song id
extern volatile u8  snd_active;
extern volatile u8  snd_sfx_req;
extern volatile u16 snd_sfx_period;
extern volatile u8  snd_sfx_vol;
extern volatile u8  snd_sfx_len;
void snd_init(void);

static u8 s_cur_song;

void sound_init(void) {
    snd_init();
    s_cur_song = 0xFF;
}

// period: MSX PSG units (the APU pulse period is one less at the same clock)
void sound_play(u16 period, u8 vol, u8 dur) {
    snd_sfx_period = period - 1;
    snd_sfx_vol = vol;
    snd_sfx_len = dur;
    snd_sfx_req = 1;                 // commit last
}

void music_play(u8 song) {
    s_cur_song = song;
    snd_active = 1;                  // busy until the NMI has started it
    snd_song_req = song;
}

void music_stop(void) {
    s_cur_song = 0xFF;
    snd_song_req = 0xFE;
}

u8 music_current(void) {
    return s_cur_song;
}

bool music_playing(void) {
    return snd_song_req != 0xFF || snd_active;
}
