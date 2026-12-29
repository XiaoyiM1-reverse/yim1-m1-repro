/* 3.1-only local stop adapter, kept outside stock code. Preserve the dispatcher
 * result before the two normal bookkeeping writes. Test against stock ARM. */
typedef unsigned int word31;
extern void stop_msc31(void);
extern void mode_release31(word31);
extern void stream_release31(void);
extern void ptp_cleanup31(word31, word31 *);
extern int dispatch_stop31(word31);
__attribute__((noinline)) int stop_result31(word31 mode) {
    if (mode == 4u) stop_msc31();
    mode_release31(mode);
    if (mode == 5u) {
        word31 args[8] = {0};
        ptp_cleanup31(2u, args);
    } else if (mode == 8u || mode == 18u) {
        stream_release31();
        if (mode == 8u) mode_release31(8u);
    }
    int result = dispatch_stop31(mode);
    *(volatile word31 *)0xc1461854u = 0u;
    *(volatile word31 *)0xc159c74cu = 0u;
    return result;
}
