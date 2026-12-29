/* RAM-only compatibility veto. Byte identity does not imply ABI compatibility.
 * Keep the original ADRP file intact. No overlay has completed 3.1 review. */
typedef unsigned int u32;
extern void checked_worker(u32 *);
void compatibility_worker(u32 *arg) {
    volatile u32 *active = (volatile u32 *)0x416d6d64u;
    volatile u32 *status = (volatile u32 *)0x416d6d68u;
    *active = 0u;
    checked_worker(arg);
    if (*status == 6u) *status = 7u;
}
