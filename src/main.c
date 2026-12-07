// balkoban-nes - main loop (same state machine as the MSX version)
#include "balkoban.h"

u8 g_cur_chapter;
u8 g_cur_level;
u8 g_frame_count;
bool g_cheat;

void main(void) {
    u8 state = STATE_TITLE;
    g_frame_count = 0;
    g_cheat = false;

    video_init();
    ctrl_init();
    sound_init();
    progress_init();
    story_init();
    save_load();

    while (1) {
        switch (state) {
        case STATE_TITLE:    bank_set_8000(BANK_MENU); state = title_run();      break;
        case STATE_PASSWORD: bank_set_8000(BANK_MENU); state = password_run();   break;
        case STATE_SELECT:   bank_set_8000(BANK_MENU); state = select_run();     break;
        case STATE_PLAY:     bank_set_8000(BANK_PLAY); state = play_run();       break;
        case STATE_MUSIC:    bank_set_8000(BANK_MENU); state = music_test_run(); break;
        case STATE_STORY:    bank_set_8000(BANK_STORY); state = story_run();   break;
        case STATE_GALLERY:  bank_set_8000(BANK_STORY); state = gallery_run(); break;
        default:             state = STATE_TITLE;      break;
        }
    }
}
