/* the engine of the module alone, for the function emulator */
#include "../src/module/fx.c"
void go(struct work *k, const struct set *s, const struct pic *m, const struct pic *v, u32 *t, s32 tw, s32 th) { fx_photo(k, s, m, v, t, tw, th); }
u32 size_of_work(void) { return sizeof(struct work); }
