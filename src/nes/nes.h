// balkoban-nes - hardware layer (src/nes/crt0.s)
#ifndef NES_H
#define NES_H

typedef unsigned char  u8;
typedef signed char    i8;
typedef unsigned short u16;
typedef signed short   i16;
typedef char           c8;
typedef u8             bool;
#define true  1
#define false 0

#define PPUCTRL   (*(volatile u8*)0x2000)
#define PPUMASK   (*(volatile u8*)0x2001)
#define PPUSTATUS (*(volatile u8*)0x2002)
#define PPUADDR   (*(volatile u8*)0x2006)
#define PPUDATA   (*(volatile u8*)0x2007)

#define VRAM_NT0  0x2000u   // name table 0 (32x30) + attributes at 0x23C0
#define VRAM_AT0  0x23C0u

extern volatile u8 frame_count;   // +1 every NMI
extern u8 ppu_ctrl;               // PPUCTRL shadow
extern u8 ppu_mask;               // PPUMASK shadow
extern u8 ppu_direct;             // 1 while rendering is off
extern u8 pal_buf[32];            // palette RAM image: 4 bg + 4 sprite palettes
extern volatile u8 pal_dirty;     // set to 1 to upload pal_buf in the next NMI

void ppu_wait_nmi(void);
void ppu_on(void);    // rendering on; afterwards only the NMI writes VRAM
void ppu_off(void);   // rendering off; afterwards C may write VRAM directly

// ppu.s - direct VRAM access, only between ppu_off() and ppu_on()
void vram_addr(u16 addr);
void vram_fill(u16 addr, u8 val, u16 n);
void vram_write(u16 addr, const u8* src, u16 n);

#endif
