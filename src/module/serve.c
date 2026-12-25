/* The page and its program from the module; everything else goes the official way (see src/f2/net.c). */
#include "mod.h"
#ifdef HAVE_MTA
#include "../mta/mta_dev.h"
#endif

extern const u8 web_index[], web_wasm[];                 /* placed behind the code by the build script */
struct request { u32 a, handle; const char *uri; };

static s32 same(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}

static s32 same_start(const char *a, const char *b)
{
    while (*b && *a == *b)
        a++, b++;
    return !*b;
}

s32 request(const struct request *m)
{
    u32 b[6];
#ifdef HAVE_MTA
    if (dev_http_request(m->handle, m->uri))
        return 1;
#endif
    if (same(m->uri, "/")) {
        if (same_start(m->uri + 2, "data="))
            return 0;
        b[1] = (u32)web_index;
        b[2] = WEB_INDEX_SIZE;
    } else if (same(m->uri, "/live.wasm")) {
        b[1] = (u32)web_wasm;
        b[2] = WEB_WASM_SIZE;
    } else
        return 0;
    b[0] = m->handle;
    b[3] = 0;                                            /* text/html */
    b[4] = 200;
    b[5] = 0x55A8;                                       /* official "mov r0, #1; bx lr": the server may give the record back */
    http_send(b);
    return 1;
}
