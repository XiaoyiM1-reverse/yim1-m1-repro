/* Isolated model. Single UI producer, one-shot OSD requests only.
 * Only reclaim an overwritten ticket while holding the consumer semaphore. */
typedef unsigned int u32;
static volatile u32 current, live, ticket, drawing;
extern void deliver31(u32);
extern int request31(u32 *);
void draw31(u32 mask) {
    drawing = 1;
    u32 saved = ticket;
    if (saved && live && saved == current) deliver31(mask);
    ticket = 0;
    drawing = 0;
}
u32 enter31(void) {
    if (live || drawing || current == ~0u) return 0;
    ++current;
    live = 1;
    return current;
}
u32 leave31(void) { live = 0; return !drawing; }
extern int take31(u32, u32, int);
extern int give31(u32, u32);
/* Producer-side polling only. Never call the stock producer while locked.
 * Read both slots, preserve other clients, and never block the draw worker. */
u32 reconcile31(void) {
    u32 id = *(volatile u32 *)0xc140e558u;
    if (!ticket || drawing || !id || take31(id, 1, 0) != 0) return 0;
    u32 primary = *(volatile u32 *)0xc1417dccu;
    u32 backup = *(volatile u32 *)0xc1417dd8u;
    u32 reclaim = !drawing && ticket && primary != (u32)draw31 && backup != (u32)draw31;
    if (give31(id, 1) != 0) return 0;
    /* Only the serialized producer can post a new draw31 after the snapshot. */
    if (reclaim) ticket = 0;
    return reclaim;
}
u32 submit31(u32 mask) {
    if (!live || ticket || drawing) return 0;
    u32 q[3] = {(u32)draw31,mask,0};
    ticket = current;
    return request31(q);
}
