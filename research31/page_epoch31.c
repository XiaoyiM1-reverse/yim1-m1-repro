/* Isolated queue contract: one UI producer, one serialized draw worker.
 * Invalidate before exit; never recycle a generation during this boot. */
typedef unsigned int u32;
static volatile u32 epoch, drawing, live_mode, draw_arg;
extern void deliver31(u32 mode, u32 arg);
u32 retire31(void) {
    live_mode = 0;
    return drawing == 0; /* zero: retain resources and retry on a later UI tick */
}
u32 begin31(u32 mode, u32 arg) {
    if (live_mode || drawing || epoch == ~0u || (mode != 2 && mode != 3)) return 0;
    ++epoch;
    draw_arg = arg;
    live_mode = mode;
    return epoch;
}
void queued31(u32 ticket) {
    if (!ticket || drawing) return;
    drawing = 1;
    u32 mode = live_mode;
    if (mode && ticket == epoch) deliver31(mode, draw_arg);
    drawing = 0;
}
