/* The processor of armemu.py once more in C: same instructions, same memory pages, a few hundred times as fast.
   Whatever is rare goes back to Python: hooks, coprocessor, Thumb, instructions that raise an error, memory that is touched for the first time.
   arm_run() works until one of these things happens and says which one; armfast.py does it and calls again. */
#include <stdint.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef int32_t s32; typedef uint64_t u64; typedef int64_t s64;
typedef struct {
    u32 r[16], n, z, c, v, t, pc;                  /* pc: address of the instruction that is being executed */
    u64 icount, limit;
    u8 **page;                                     /* 1 << 20 pointers to the 4 KB pages, 0 = not touched yet */
    u8 *hookpage;                                  /* 1 << 20 bytes, 1 = this page has hooks */
    u32 *hooks;                                    /* 4096 places, hash of the hook addresses; ~0 = free */
    u8 *(*fault)(u32 page);                        /* Python makes the page */
    s64 (*io)(u32 addr, u32 size);                 /* reading a hardware register; -1 = take the memory */
    void (*wrote)(u32 addr, u32 size, u32 value);  /* log_w of Python, called before the writing */
    u8 *watch;                                     /* 1 << 20 bytes, 1 = writing to this page is reported; 0 = no log */
    u32 from, to;                                  /* reported only when the writing instruction lies between these addresses */
    u32 io_on, failed;                             /* failed: a Python function has raised an error */
    u32 status, irq_off;                           /* status 1: the interrupt mask counts (simcore.py) */
} M;
enum { RETURNED, LIMIT, HOOK, STEP, FAILED, UNMASKED };
#define MAGIC 0xFFFF0000u

static inline u8 *at(M *m, u32 a) { u8 *p = m->page[a >> 12]; return p ? p : m->fault(a >> 12); }
static inline u32 rd(M *m, u32 a, u32 sz) {
    if (m->io_on && a >> 29 == 1) { s64 v = m->io(a, sz); if (v >= 0) return (u32)v; }
    u8 *p = at(m, a); a &= 0xFFF;
    return sz == 4 ? *(u32 *)(p + (a & ~3u)) : sz == 1 ? p[a] : *(u16 *)(p + (a & ~1u));
}
static inline void wr(M *m, u32 a, u32 sz, u32 v) {
    if (m->watch && m->watch[a >> 12] && m->pc >= m->from && m->pc < m->to) m->wrote(a, sz, sz == 4 ? v : v & ((1u << 8 * sz) - 1));
    u8 *p = at(m, a); a &= 0xFFF;
    if (sz == 4) *(u32 *)(p + (a & ~3u)) = v; else if (sz == 1) p[a] = (u8)v; else *(u16 *)(p + (a & ~1u)) = (u16)v;
}
static inline u32 shift(u32 ty, u32 v, u32 n, u32 *c, int imm) {
    if (!n && !(imm && ty)) return v;
    if (ty == 0) { if (n < 32) { *c = v >> (32 - n) & 1; return v << n; } *c = n == 32 ? v & 1 : 0; return 0; }
    if (ty == 1) { if (!n) n = 32; if (n < 32) { *c = v >> (n - 1) & 1; return v >> n; } *c = n == 32 ? v >> 31 : 0; return 0; }
    if (ty == 2) { if (!n || n >= 32) { *c = v >> 31; return *c ? ~0u : 0; } *c = v >> (n - 1) & 1; return (u32)((s32)v >> n); }
    if (!n) { u32 x = *c << 31 | v >> 1; *c = v & 1; return x; }
    n &= 31; if (n) v = v >> n | v << (32 - n);
    *c = v >> 31; return v;
}
static inline u32 add(M *m, u32 a, u32 b, u32 cin, u32 set) {
    u64 t = (u64)a + b + cin; u32 x = (u32)t;
    if (set) { m->n = x >> 31; m->z = !x; m->c = t >> 32 != 0; m->v = (~(a ^ b) & (a ^ x)) >> 31; }
    return x;
}
static inline int passes(M *m, u32 c) {
    switch (c) {
    case 0: return m->z; case 1: return !m->z; case 2: return m->c; case 3: return !m->c; case 4: return m->n; case 5: return !m->n;
    case 6: return m->v; case 7: return !m->v; case 8: return m->c && !m->z; case 9: return !m->c || m->z; case 10: return m->n == m->v;
    case 11: return m->n != m->v; case 12: return !m->z && m->n == m->v; case 13: return m->z || m->n != m->v; }
    return 1;
}
static inline s32 half(u32 v, u32 top) { return (int16_t)(top ? v >> 16 : v); }
static inline u32 sat(s64 x) { return (u32)(s32)(x > INT32_MAX ? INT32_MAX : x < INT32_MIN ? INT32_MIN : x); }

__attribute__((visibility("default"))) int arm_run(M *m, int skip) {
    u32 *r = m->r;
    for (;;) {
        u32 pc = r[15], w, cond;
        if (!skip) {
            if (pc == MAGIC) return RETURNED;
            if (m->icount >= m->limit) return LIMIT;
            m->icount++; m->pc = pc;
            if (m->hookpage[pc >> 12]) for (u32 i = pc * 2654435761u >> 20; m->hooks[i] != ~0u; i = (i + 1) & 4095) if (m->hooks[i] == pc) return HOOK;
        }
        skip = 0;
        if (m->t || !m->page[pc >> 12]) return STEP;
        w = *(u32 *)(m->page[pc >> 12] + (pc & 0xFFF)); cond = w >> 28;
        if (!w) return STEP;
        if (cond == 15) { if ((w & 0xFD70F000) == 0xF550F000) { r[15] = pc + 4; continue; } return STEP; }
        if (cond != 14 && !passes(m, cond)) { r[15] = pc + 4; continue; }
        r[15] = pc + 8;
        switch (w >> 25 & 7) {
        case 5: if (w >> 24 & 1) r[14] = pc + 4; r[15] = pc + 8 + ((s32)(w << 8) >> 6); continue;
        case 0: case 1:
            if (!(w >> 25 & 1) && (w & 0x90) == 0x90) {                       /* multiply, swap, halfword and double transfers */
                u32 sh = w >> 5 & 3, d = w >> 12 & 15, n = w >> 16 & 15, a = w & 15, s = w >> 8 & 15;
                if (!sh) {
                    if (w >> 24 & 1) { u32 sz = w >> 22 & 1 ? 1 : 4, p = r[n], v = r[a], o = rd(m, p, sz); wr(m, p, sz, v); r[d] = o; }
                    else if (!(w >> 23 & 1)) { u32 x = r[a] * r[s] + (w >> 21 & 1 ? r[d] : 0); r[n] = x; if (w >> 20 & 1) { m->n = x >> 31; m->z = !x; } }
                    else {
                        u64 x = w >> 22 & 1 ? (u64)((s64)(s32)r[a] * (s32)r[s]) : (u64)r[a] * r[s];
                        if (w >> 21 & 1) x += (u64)r[n] << 32 | r[d];
                        r[d] = (u32)x; r[n] = (u32)(x >> 32); if (w >> 20 & 1) { m->n = (u32)(x >> 63); m->z = !x; }
                    }
                    break;
                }
                u32 base = r[n], off = w >> 22 & 1 ? (w >> 4 & 0xF0) | (w & 15) : r[a], ea = w >> 23 & 1 ? base + off : base - off, p = w >> 24 & 1 ? ea : base;
                int wb = !(w >> 24 & 1) || w >> 21 & 1;
                if (w >> 20 & 1) {
                    if (d == 15) { r[15] = pc; return STEP; }
                    u32 v = rd(m, p, sh == 2 ? 1 : 2); if (sh == 2 && v & 0x80) v |= 0xFFFFFF00; if (sh == 3 && v & 0x8000) v |= 0xFFFF0000;
                    if (wb) r[n] = ea; r[d] = v;
                } else if (sh == 1) { wr(m, p, 2, r[d]); if (wb) r[n] = ea; }
                else {
                    if (d >= 14) { r[15] = pc; return STEP; }
                    if (sh == 2) { u32 v = rd(m, p, 4), v1 = rd(m, p + 4, 4); if (wb) r[n] = ea; r[d] = v; r[d + 1] = v1; }
                    else { wr(m, p, 4, r[d]); wr(m, p + 4, 4, r[d + 1]); if (wb) r[n] = ea; }
                }
                break;
            }
            if ((w & 0x01900000) == 0x01000000) {                             /* status register, BX, BLX, CLZ, saturating and 16-bit multiply */
                u32 o1 = w >> 21 & 3, o2 = w >> 4 & 15, a = w & 15, d = w >> 12 & 15, n = w >> 16 & 15, s = w >> 8 & 15;
                if (w >> 25 & 1 || (o2 == 0 && o1 & 1)) {                     /* MSR */
                    u32 x = w >> 25 & 1 ? w & 0xFF : r[a];
                    if (!(w >> 25 & 1)) {
                        if (m->status && o1 >> 1) { r[15] = pc; return STEP; }
                        if (w >> 19 & 1) { m->n = x >> 31; m->z = x >> 30 & 1; m->c = x >> 29 & 1; m->v = x >> 28 & 1; }
                    }
                    if (m->status && w >> 16 & 1 && o1 == 1) {
                        u32 off = x >> 7 & 1, look = m->irq_off && !off;
                        m->irq_off = off; if (look) { r[15] = pc + 4; return UNMASKED; }
                    }
                    break;
                }
                if (o2 == 0) { r[d] = m->n << 31 | m->z << 30 | m->c << 29 | m->v << 28 | (m->status ? (m->irq_off ? 0xC0 : 0) | 0x13 : 0x1F); break; }
                if (o1 == 1 && (o2 == 1 || o2 == 3)) { u32 v = r[a]; if (o2 == 3) r[14] = pc + 4; m->t = v & 1; r[15] = v & (v & 1 ? ~1u : ~3u); continue; }
                if (o2 == 1 && o1 == 3) { r[d] = r[a] ? (u32)__builtin_clz(r[a]) : 32; break; }
                if (o2 == 5) { s64 x = (s32)r[a], y = (s32)r[n]; if (o1 & 2) y = (s32)sat(2 * y); r[d] = sat(o1 & 1 ? x - y : x + y); break; }
                if ((o2 & 9) == 8) {
                    u32 x = w >> 5 & 1, y = w >> 6 & 1;
                    if (o1 == 0) r[n] = (u32)(half(r[a], x) * half(r[s], y)) + r[d];
                    else if (o1 == 1) r[n] = (u32)(((s64)(s32)r[a] * half(r[s], y)) >> 16) + (x ? 0 : r[d]);
                    else if (o1 == 2) { u64 q = ((u64)r[n] << 32 | r[d]) + (u64)(s64)(half(r[a], x) * half(r[s], y)); r[d] = (u32)q; r[n] = (u32)(q >> 32); }
                    else r[n] = (u32)(half(r[a], x) * half(r[s], y));
                    break;
                }
                r[15] = pc; return STEP;
            }
            {                                                                 /* data processing */
                u32 op = w >> 21 & 15, set = w >> 20 & 1, d = w >> 12 & 15, v, cy = m->c, a, x, f;
                if (d == 15 && set && (op < 8 || op > 11)) { r[15] = pc; return STEP; }
                if (w >> 25 & 1) { u32 rot = (w >> 8 & 15) * 2; v = w & 255; if (rot) { v = v >> rot | v << (32 - rot); cy = v >> 31; } }
                else if (w >> 4 & 1) v = shift(w >> 5 & 3, r[w & 15] + ((w & 15) == 15 ? 4 : 0), r[w >> 8 & 15] & 255, &cy, 0);
                else v = shift(w >> 5 & 3, r[w & 15], w >> 7 & 31, &cy, 1);
                a = r[w >> 16 & 15]; f = 1;                                   /* f: the shifter gives the carry */
                switch (op) {
                case 0: case 8: x = a & v; break; case 1: case 9: x = a ^ v; break; case 12: x = a | v; break; case 13: x = v; break; case 14: x = a & ~v; break; case 15: x = ~v; break;
                case 2: x = add(m, a, ~v, 1, set); f = 0; break; case 3: x = add(m, v, ~a, 1, set); f = 0; break; case 4: x = add(m, a, v, 0, set); f = 0; break;
                case 5: x = add(m, a, v, m->c, set); f = 0; break; case 6: x = add(m, a, ~v, m->c, set); f = 0; break; case 7: x = add(m, v, ~a, m->c, set); f = 0; break;
                case 10: add(m, a, ~v, 1, 1); f = 0; x = 0; break; default: add(m, a, v, 0, 1); f = 0; x = 0; }
                if (set && f) { m->n = x >> 31; m->z = !x; m->c = cy; }
                if (op >= 8 && op <= 11) break;
                if (d == 15) { r[15] = x & ~3u; continue; }
                r[d] = x; break;
            }
        case 2: case 3: {                                                     /* word and byte transfers */
            if (w >> 25 & 1 && w >> 4 & 1) { r[15] = pc; return STEP; }
            u32 n = w >> 16 & 15, d = w >> 12 & 15, sz = w >> 22 & 1 ? 1 : 4, base = r[n], cy = m->c, off = w >> 25 & 1 ? shift(w >> 5 & 3, r[w & 15], w >> 7 & 31, &cy, 1) : w & 0xFFF;
            u32 ea = w >> 23 & 1 ? base + off : base - off, p = w >> 24 & 1 ? ea : base; int wb = !(w >> 24 & 1) || w >> 21 & 1;
            if (w >> 20 & 1) {
                u32 v = rd(m, p, sz); if (sz == 4 && p & 3) { u32 k = (p & 3) * 8; v = v >> k | v << (32 - k); }
                if (wb) r[n] = ea;
                if (d == 15) { if (m->failed) return FAILED; m->t = v & 1; r[15] = v & (v & 1 ? ~1u : ~3u); continue; }
                r[d] = v;
            } else { wr(m, p, sz, r[d] + (d == 15 ? 4 : 0)); if (wb) r[n] = ea; }
            break; }
        case 4: {                                                             /* several registers */
            if (w >> 22 & 1) { r[15] = pc; return STEP; }
            u32 n = w >> 16 & 15, list = w & 0xFFFF, k = (u32)__builtin_popcount(list), base = r[n], up = w >> 23 & 1, pre = w >> 24 & 1, nb = up ? base + 4 * k : base - 4 * k;
            u32 p = up ? base + (pre ? 4 : 0) : base - 4 * k + (pre ? 0 : 4), v[16];
            if (w >> 20 & 1) {
                for (u32 i = 0, j = 0; i < 16; i++) if (list >> i & 1) v[i] = rd(m, p + 4 * j++, 4);
                if (w >> 21 & 1 && !(list >> n & 1)) r[n] = nb;
                for (u32 i = 0; i < 15; i++) if (list >> i & 1) r[i] = v[i];
                if (list >> 15) { if (m->failed) return FAILED; m->t = v[15] & 1; r[15] = v[15] & (v[15] & 1 ? ~1u : ~3u); continue; }
            } else {
                for (u32 i = 0, j = 0; i < 16; i++) if (list >> i & 1) wr(m, p + 4 * j++, 4, r[i] + (i == 15 ? 4 : 0));
                if (w >> 21 & 1) r[n] = nb;
            }
            break; }
        default: r[15] = pc; return STEP;                                     /* coprocessor, software interrupt */
        }
        if (m->failed) return FAILED;
        r[15] = pc + 4;
    }
}
