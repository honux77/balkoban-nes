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
extern u8 irq_split;      // story screen split scanline (0 = off)
extern u8 ppu_ctrl;               // PPUCTRL shadow
extern u8 ppu_mask;               // PPUMASK shadow
extern u8 ppu_direct;             // 1 while rendering is off
extern u8 pal_buf[32];            // palette RAM image: 4 bg + 4 sprite palettes
extern volatile u8 pal_dirty;     // set to 1 to upload pal_buf in the next NMI
#define VBUF_SIZE 80              // must match crt0.s
extern u8 vbuf[VBUF_SIZE];        // VRAM update packets: addr hi, addr lo, n, data
extern volatile u8 vbuf_len;      // committed bytes; the NMI applies and clears it
#define OAM ((u8*)0x0200)         // sprite shadow, DMA'd every NMI: y, tile, attr, x

void ppu_wait_nmi(void);
void ppu_on(void);    // rendering on; afterwards only the NMI writes VRAM
void ppu_off(void);   // rendering off; afterwards C may write VRAM directly

// ppu.s - direct VRAM access, only between ppu_off() and ppu_on()
void vram_addr(u16 addr);
void vram_fill(u16 addr, u8 val, u16 n);
void vram_write(u16 addr, const u8* src, u16 n);

// bank.s - MMC3 PRG banks. Data banks are mapped at $A000.
extern u8 bank_a000;   // bank currently mapped at $A000 by main code
extern u8 bank_8000;   // code bank at $8000
void bank_set_a000(u8 bank);
void bank_set_8000(u8 bank);   // only from the fixed bank ($C000-$FFFF)
void bank_copy(u8 bank, const void* src, void* dst, u16 n);   // src in $A000-$BFFF

#endif
