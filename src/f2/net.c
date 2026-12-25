/* "Photos to phone": hotspot from the menu, QR codes on the hotspot page, web page from the camera.
 *
 * Connection Setup, lower right part (it used to show the QR code of the app)  -> photos_start
 * hotspot page 0x1D00: first the code that joins the network, after a phone has joined the code that opens the page
 * web server: "/" and "/live.wasm" come from here, everything else goes the official way (commands, 404) */
#include "m1fw.h"

#define MODE_STATE MEM32(0xC15579DC)                     /* 1 waiting, 2 a phone has joined */
#define OPENED_FROM MEM32(0xC09CCC4C)                    /* page that was open before the hotspot page */
#define NAME_BUF ((volatile u8 *)0xC1434554)
#define PASS_BUF ((volatile u8 *)0xC1434575)
#define PLANE 2
#define WHITE 0xC5
#define BLACK 0x43
#define PAGE_BG 0xD8
#define TEXT_JOIN 83                                     /* two texts of the firmware that no page uses */
#define TEXT_OPEN 199

extern const u8 web_index[], web_wasm[];                 /* placed behind the code by the build script */
extern const u32 qr_join[], qr_open[];                   /* number of modules, then one word per row, bit 31 = left */

static u32 ours;                                         /* the hotspot was started from our menu entry */

static void copy_text(volatile u8 *d, const char *s)
{
    while ((*d++ = (u8)*s++))
        ;
}

void photos_start(void)
{
    if (ap_state() != 0 || forbidden() != 0 || card_state() != 1)
        return;
    copy_text(NAME_BUF, NET_NAME);
    copy_text(PASS_BUF, NET_PASS);
    ours = 1;
    ap_start(0);                                         /* copies both, opens the hotspot page */
    ap_names();                                          /* the camera's own name and password back into the buffers */
}

static void code(const u32 *q, u32 x0, u32 y0, u32 px)
{
    u32 n = q[0], r, c, a;
    fill_rect(PLANE, x0, y0, (n + 8) * px, (n + 8) * px, WHITE);
    x0 += 4 * px;
    y0 += 4 * px;
    for (r = 0; r < n; r++, y0 += px) {
        u32 w = q[1 + r];
        for (c = 0; c < n; c = a) {
            u32 dark = w << c >> 31;
            for (a = c + 1; a < n && (w << a >> 31) == dark; a++)
                ;
            if (dark)
                fill_rect(PLANE, x0 + c * px, y0, (a - c) * px, px, BLACK);
        }
    }
}

static void line_id(u32 id, u32 middle)
{
    u32 o[8], k;
    for (k = 0; k < 8; k++)
        o[k] = 0;
    o[1] = id;
    o[6] = 2;                                            /* style: 24 pixels, white */
    draw_text(PLANE, 360 - (text_width(id, 2) >> 1), middle, 0, 0x18, o);
}

static void line_ascii(const char *s, u32 top)
{
    u32 o[11], k;
    u16 w[2] = {0, 0};
    for (k = 0; k < 11; k++)
        o[k] = 0;
    copy_text((volatile u8 *)o, s);
    o[10] = 1;                                           /* font: 24 pixels */
    ascii_width(o, w);
    o[8] = (360 - (w[0] >> 1)) | top << 16;
    draw_ascii(PLANE, o, 0);
}

static void codes(void)
{
    u32 joined = MODE_STATE == 2;
    code(joined ? qr_open : qr_join, 244, 8, 7);
    fill_rect(PLANE, 0, 316, 720, 164, PAGE_BG);
    line_id(joined ? TEXT_OPEN : TEXT_JOIN, 352);
    line_ascii(joined ? "http://192.168.0.10" : NET_NAME "   " NET_PASS, 384);
}

void photos_page(void)                                   /* from the page's draw function */
{
    if (OPENED_FROM != 0x2200)                           /* the phone app has started the hotspot */
        ours = 0;
    if (ours)
        codes();
}

void photos_state(u32 plane, u32 zero)                   /* in place of the function that redraws the state text */
{
    wifi_state_text(plane, zero);
    if (ours)
        codes();
}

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

/* 1 = answered.  The server has put a 0 in place of the '?', so a command arrives as "/", 0, "data=...": that one belongs to
 * the official code.  Without a '?' the bytes behind the 0 are left over from an earlier request in the same buffer. */
s32 web_request(const struct request *m)
{
    u32 b[6];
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
    b[5] = 0x55A8;                                       /* called when everything is sent, 1 = the server may give the request's
                                                            record back (official function: mov r0, #1; bx lr); 0 would keep it */
    http_send(b);
    return 1;
}

__asm__(".text\n"
        /* 17C358, finger lifted on Connection Setup: r0 = item - 2, 2 = nothing under the finger; frame {r4, lr}, then the
           caller's 28 bytes with the touch block at +18 */
        ".global tap_v\ntap_v: cmp r0, #2\n bne old_tap\n ldrsh r0, [sp, #0x24]\n cmp r0, #360\n ldrshge r0, [sp, #0x26]\n"
        " cmpge r0, #208\n poplt {r4, pc}\n bl photos_start\n pop {r4, pc}\n"
        /* 185E74, last text call of the hotspot page: draw ours, then the text */
        ".global page_v\npage_v: push {r0-r7, lr}\n bl photos_page\n pop {r0-r7, lr}\n b draw_text\n"
        /* 14F5B0, web request: r4 = message, frame {r0, r4, r5, r6, pc} */
        ".global http_v\nhttp_v: mov r0, r4\n bl web_request\n cmp r0, #0\n ldreq r0, [r4, #8]\n beq http_official\n pop {r0, r4, r5, r6, pc}\n");
