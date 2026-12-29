/* RAM experiment. Low byte: attempt 1..3, next byte: wait ticks.
 * Bit 31 owns the single queued/running job; 4 is terminal for this mount. */
#define BUSY31 0x80000000u
static void retry31(void) {
    u32 count = posted & 255u;
    posted = count < 3u ? (count | (32u << 8)) : 4u;
}
void hook_tick(void) {
    u32 arg = 0u, state = posted;
    if (loaded || (state & BUSY31)) return;
    if (MEM32(SD_READY_1) != 1u) { posted = 0u; return; }
    if (!ready() || state == 4u) return;
    if (state >= 256u) { posted = state - 256u; return; }
    if (state >= 3u) return;
    posted = BUSY31 | (state + 1u);
    if (work_post(plus_load, &arg, 4u) != 0) retry31();
}
