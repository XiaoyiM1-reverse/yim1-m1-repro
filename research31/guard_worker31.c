/* Offline integration fixture. Preserve the author's load and cache sequence. */
typedef unsigned int u32;
extern int overlay_equal(const volatile u32 *, const volatile u32 *, u32);
void checked_worker(u32 *arg) {
    volatile u32 *status = (volatile u32 *)0x416d6d68u;
    const volatile u32 *hdr = (const volatile u32 *)0x415da000u;
    *status = 5u;
    if (hdr[2] != 0xcb8e4u || hdr[7] != 0x75f00u) return;
    ((void (*)(u32 *))0x015f7a35u)(arg);
    /* In this paired RAM fixture the Thumb worker marks read success as
       pending (6), never as ready (0). Publish once, after the comparison. */
    if (*status == 6u) {
        int equal = overlay_equal((const volatile u32 *)0x4164ff00u,
                                  (const volatile u32 *)0x455f0000u,350692u);
#ifdef M1_ADRP_PENDING_REVIEW
        *status = equal ? 6u : 5u;
#else
        *status = equal ? 0u : 5u;
#endif
    }
}
