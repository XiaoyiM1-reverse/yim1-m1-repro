/* Stubbed Live Photo audio recorder for the dedicated MTA edition of M1PLUS.BIN.
 * Reclaims the 756 KB PCM ring buffer (0x015FF000..0x016BBFFF) for MTA code + TLS buffers. */
#include "../module/xh.h"

void snd_reset(void) {}
void snd_step(void) {}
void snd_hold(u32 a) { (void)a; }
void snd_release(void) {}
void snd_burst_over(void) {}
u32  snd_range(u32 a, u32 b, u8 *c) { (void)a; (void)b; (void)c; return 0; }
void snd_report(u32 a) { (void)a; }
void snd_next_shot(void) {}
u32  snd_yield(u32 from) { (void)from; return 0; }
void snd_burst(void) {}
void snd_stop(void) {}
