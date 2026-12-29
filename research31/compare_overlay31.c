/* Offline ABI test: compare the resident overlay against the re-read copy.
 * Both buffers must be stable and mapped through the same uncached view.
 * Equality is a consistency check, not authentication. */
typedef unsigned int u32;
int overlay_equal(const volatile u32 *resident, const volatile u32 *loaded, u32 size) {
    if (size != 350692u || !resident || !loaded || resident == loaded ||
        (((u32)resident | (u32)loaded) & 3u)) return 0;
    for (u32 i = 0; i < size / 4u; ++i)
        if (resident[i] != loaded[i]) return 0;
    return 1;
}
