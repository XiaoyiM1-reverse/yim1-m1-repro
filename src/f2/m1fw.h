/* Functions and variables of the official firmware 3.2-cn that our code uses.  Addresses: tools/fwsym.py. */
#ifndef M1FW_H
#define M1FW_H
typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned int u32;
typedef signed int s32;

/* kernel */
extern u32 now_ms(void);
extern s32 dly_tsk(u32 ms);
extern s32 acre_tsk(const u32 *packet);
extern s32 sta_tsk(u32 id, u32 code);                           /* start; the task must be new or ended */

/* live view and photo files */
extern u32 cur_frame(void);                                     /* newest live view frame, address >> 2 */
extern void frame_size(u32 *w, u32 *h, u32 mode);
extern s32 hw_jpeg(u32 src, u32 dst, u32 w, u32 h, u32 quality, u32 zero, u32 limit);
extern u32 net_active(void);
extern u32 panorama(void);                                      /* 1 = the mode of that name is on */
extern s32 api_write(u32 *handle, const void *data, u32 n, u32 *result);
extern s32 close_photo(u32 mode);
extern s32 photo_job(u32 a);                                    /* the whole shot, returns after the last exposure */
extern u32 free_bytes(void);                                    /* free space on the card, at most FFFFFC00 */

/* files by name (notes/net_space.md section 5), jobs of the file task, caches; the ranges include both ends */
extern s32 file_open(u32 *handle, const char *path, u32 mode);  /* 0 = ok */
extern u32 file_size(u32 *handle);
extern s32 file_read(u32 *handle, void *to, u32 n);             /* 0 = ok, handle[3] = bytes read */
extern s32 file_close(u32 *handle);
extern s32 file_job(void (*f)(u32 *), const u32 *data, u32 n);  /* f(copy of data) in the file task */
extern void dcache_clean(u32 first, u32 last);                  /* write back and forget */
extern void dcache_drop(u32 first, u32 last);                   /* forget */
extern void icache_flush(void);

/* hotspot */
extern u32 ap_state(void);                                      /* 0 off, 1 on, 2 a phone has an address */
extern u32 forbidden(void);
extern u32 card_state(void);                                    /* 1 = usable */
extern void ap_start(u32 type);
extern void ap_names(void);                                     /* the camera's own name and password back */
extern void http_send(const void *block);

/* screen */
extern void fill_rect(u32 plane, u32 x, u32 y, u32 w, u32 h, u32 colour);
extern void draw_text(u32 plane, u32 x, u32 middle, u32 unused, u32 h, const void *object);
extern u32 text_width(u32 id, u32 style);
extern void draw_ascii(u32 plane, void *object, u32 zero);
extern void ascii_width(const void *object, u16 *w);
extern void wifi_state_text(u32 plane, u32 zero);

/* our own memory, C15D8000..C16D6FFF: inside the section .heap (C15D7BA0..C16D7B9F), which the firmware reserves and never uses */
#define SAFE 0x015D8000u                                 /* live.c: state, index, stack */
#define PLUS 0xC15DA000u                                 /* plus.c: a module from the card */
#define PLUSMAX 0xFD000u

#define CARD_READY 0xC14010D0u                           /* 1 = card usable; the official write and close look at it, too */
#define MEM8(a) (*(volatile u8 *)(a))
#define MEM16(a) (*(volatile u16 *)(a))
#define MEM32(a) (*(volatile u32 *)(a))
#endif
