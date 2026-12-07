// balkoban-nes - NES pad (port 1)
#include "balkoban.h"

#define JOY1          (*(volatile u8*)0x4016)
#define INPUT_DELAY   12   // frames before auto-repeat starts
#define INPUT_REPEAT  2    // frames between repeats (+4 frames of slide)

u8 g_held;
u8 g_pressed;
u8 g_released;

static u8 s_repeat_timer;

void ctrl_init(void) {
    g_held = 0;
    g_pressed = 0;
    g_released = 0;
    s_repeat_timer = 0;
}

// Pad bits in read order: A, B, Select, Start, Up, Down, Left, Right
static u8 read_pad(void) {
    u8 i, b = 0;
    JOY1 = 1;
    JOY1 = 0;
    for (i = 0; i < 8; i++)
        b = (u8)(b << 1) | (JOY1 & 1);
    return b;
}

void ctrl_update(void) {
    u8 p = read_pad();
    u8 b = 0;
    if (p & 0x80) b |= BTN_A;
    if (p & 0x40) b |= BTN_B;
    if (p & 0x20) b |= BTN_SELECT;
    if (p & 0x10) b |= BTN_START;
    if (p & 0x08) b |= BTN_UP;
    if (p & 0x04) b |= BTN_DOWN;
    if (p & 0x02) b |= BTN_LEFT;
    if (p & 0x01) b |= BTN_RIGHT;

    g_pressed  = b & (u8)~g_held;
    g_released = g_held & (u8)~b;
    g_held = b;
}

// Direction for the play field: immediate on press, then auto-repeat
u8 ctrl_dir_repeat(void) {
    u8 dir = g_held & BTN_DIRS;
    if (!dir) {
        s_repeat_timer = 0;
        return 0;
    }
    if (g_pressed & BTN_DIRS) {
        s_repeat_timer = INPUT_DELAY;
        return g_pressed & BTN_DIRS;   // newest direction wins
    }
    if (s_repeat_timer) {
        s_repeat_timer--;
        return 0;
    }
    s_repeat_timer = INPUT_REPEAT;
    return dir;
}

void ctrl_wait_release(void) {
    do {
        wait_frame();
        ctrl_update();
    } while (g_held);
}
