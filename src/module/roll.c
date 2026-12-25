/* Film roll, like the film camera mode of the X half: 36, 54 or 72 photos with one film and one way of taking them.  While a roll is in there is no
 * menu, no playback, no movie and no photo on the screen; after every photo the film has to be wound on with the dial.
 *
 * State: three words of the official settings store (xh.h).  A photo is counted at its exposure; when its file is closed it gets a line in the
 * roll's list on the card, \ROLLS\Rxxxxxxx.TXT.  The words go into the store's memory block soon after and to the flash with the next official commit
 * (every setting, switching off): no write to the flash for a photo.  If the battery was taken out before, the list knows better. */
#include "xh.h"

#define FILENAME ((volatile const char *)0xC14093F0)     /* "P0000012JPG", photo whose file has just been closed */
#define FOLDER ((volatile const char *)0xC14038D4)       /* "604YICAM" */
#define REVIEW MEM8(0xC1401134)                          /* seconds that the camera side shows a new photo; with a value the live view does not come back by itself */
#define LINE 32u

extern u32 clock_now(void);                              /* 109F50: seconds since 1970, asks the clock chip: only in the worker task */
extern s32 whole_file(char *path, const void *data, u32 n);

static volatile u32 owed;                                /* exposures whose first file is not closed yet */
static volatile u32 missed;                              /* lines that did not reach the list */
static volatile u32 dirty, posted;                       /* the words have changed and are not in the store's block yet; the job that puts them there is on its way */

u32 roll_owed(void) { return owed; }
u32 roll_on(void) { return ROLL >> 24 == 'R' && roll_state() && roll_size(); }

u32 div32(u32 a, u32 b)
{
    u32 q = 0, k = 1;
    if (!b)
        return 0;
    while (b < a && !(b >> 31))
        b <<= 1, k <<= 1;
    for (; k; k >>= 1, b >>= 1)
        if (a >= b)
            a -= b, q |= k;
    return q;
}

static void change(u32 clear, u32 set)                   /* several tasks change the word */
{
    dis_dsp();
    ROLL = (ROLL & ~clear) | set;
    ena_dsp();
}

/* Into the block that goes to the flash with the next official commit.  The store has no lock and its writer is the worker task: only there, or while
 * the worker task waits. */
static void keep(void)
{
    dirty = 0;
    store_item(1, ITEM_ROLL);
    store_item(1, ITEM_FIRST);
    store_item(1, ITEM_LAST);
    store_item(1, ITEM_SETUP);
}
static void save_job(u32 *unused)                        /* worker task */
{
    (void)unused;
    keep();
    store_commit();
}
static void keep_job(u32 *unused)                        /* worker task */
{
    (void)unused;
    posted = 0;
    keep();
}
void roll_flush(void)
{
    if (dirty)
        keep();
}
void roll_tick(u32 restarted)
{
    u32 d = 0;
    if (restarted)
        owed = posted = 0;
    if (dirty && !posted)
        posted = 1, file_job(keep_job, &d, 4);
}
static void save(void)
{
    u32 d = 0;
    file_job(save_job, &d, 4);
}

void setup_change(u32 clear, u32 set)
{
    SETUP = (setup() & ~clear) | set;
    save();
}

/* ------------------------------------------------------------------------------------------------- begin and end */
u32 roll_trouble(void)
{
    return slot_now() > 4 || panorama() ? NO_MODE : HDR ? NO_HDR : RAW_ONLY ? NO_JPG : get_prop(PROP_LAPSE) == 1 ? NO_LAPSE :
           get_prop(PROP_AEB) || get_prop(PROP_WBB) ? NO_BRACKET : get_prop(PROP_DRIVE) == 1 ? NO_DRIVE : FINE;                /* while bracketing is on the camera does not let the drive mode be changed */
}

u32 roll_refused(void)
{
    u32 why = roll_trouble();
    return card_state() != 1 || MEM32(CARD_READY) != 1 ? NO_CARD : why ? why : net_active() || ap_state() ? NO_WIFI :
           setup() & S_UPRIGHT && ASPECT ? NO_43 : !PICTURES_LEFT ? NO_ROOM : owed || !photos_rest() ? NO_REST : FINE;
}

static void list_name(char *path);
static void begin_job(u32 *unused)                       /* worker task, before anything that a press can start there */
{
    char path[24];
    u32 h[4], n;
    (void)unused;
    ROLL_FIRST = clock_now();
    for (n = 0; n < 50; n++, ROLL_FIRST++) {             /* the clock may stand still: a list that exists belongs to another roll */
        list_name(path);
        h[0] = h[1] = h[2] = h[3] = 0;
        if (file_open(h, path, 0))
            break;
        file_close(h);
    }
    keep();
    store_commit();
}

u32 roll_begin(void)                                     /* user interface task */
{
    static const u8 sizes[4] = {36, 54, 72, 36};
    u32 s = setup(), d = 0, why = roll_refused();
    if (why)
        return why;
    ROLL_LAST = 0;
    owed = 0;
    ROLL = 'R' << 24 | (u32)sizes[s >> 2 & 3] << 16 | (s & 3) << 6 | (s >> 2 & (R_DATE | R_FINDER | R_UPRIGHT)) | READY;
    file_job(begin_job, &d, 4);
    apply_prop(PROP_COLOUR);                             /* the film's colours, in the live view too */
    return FINE;
}
_Static_assert(S_DATE >> 2 == R_DATE && S_FINDER >> 2 == R_FINDER && S_UPRIGHT >> 2 == R_UPRIGHT, "options are shifted by two");

void roll_end(void)                                      /* user interface task; number and list stay: "last roll" */
{
    static const u8 seconds[] = {0, 1, 2, 3, 4, 6};      /* 52A5E2, as the official converter 41570 */
    u32 v = get_prop(PROP_REVIEW);
    change(3, OFF);
    REVIEW = v < 6 ? seconds[v] : 0;
    apply_prop(PROP_COLOUR);
    save();
}

void roll_wind(void)
{
    if (roll_state() == EXPOSED)
        change(3, READY), dirty = 1;
}

/* Showing a new photo on the screen has two users: the photo page asks the setting (12E260, pages.c), the camera side this byte.  Both have to say
 * "not at all" during a roll; the user's setting stays as it is. */
void roll_quiet(void)
{
    if (roll_on() && REVIEW)
        REVIEW = 0;
}

/* ------------------------------------------------------------------------------------------------- the photos */
void roll_exposed(void)                                  /* an exposure begins */
{
    u32 n;
    if (!roll_on() || roll_state() == FULL)
        return;
    dis_dsp();
    n = roll_taken() + 1;
    ROLL = (ROLL & ~0xFF03u) | n << 8 | (n >= roll_size() ? FULL : EXPOSED);
    owed++;
    ena_dsp();
}

static void list_name(char *path)
{
    u32 k, i;
    for (k = 0; k < 8; k++)
        path[k] = "\\ROLLS\\R"[k];
    for (i = 0; i < 7; i++)
        path[k++] = "0123456789ABCDEF"[ROLL_FIRST >> (24 - 4 * i) & 15];
    for (i = 0; i < 5; i++)
        path[k++] = ".TXT"[i];
}

/* save task: "604YICAM\P0000012.JPG 12/36", one line of 32 bytes for a photo; of RAW + JPEG the JPEG */
static void list(u32 n)
{
    char path[24], line[LINE];
    u32 h[4], res[2], i, e, size = roll_size();
    list_name(path);
    for (i = 0; i < LINE; i++)
        line[i] = ' ';
    for (i = 0; i < 8; i++)
        line[i] = FOLDER[i];
    line[8] = '\\';
    for (i = 0; i < 8; i++)
        line[9 + i] = FILENAME[i];
    line[17] = '.', line[18] = 'J', line[19] = 'P', line[20] = 'G';
    line[22] = (char)('0' + n / 10), line[23] = (char)('0' + n % 10), line[24] = '/', line[25] = (char)('0' + size / 10), line[26] = (char)('0' + size % 10);
    line[30] = '\r', line[31] = '\n';
    for (i = 0; ; i++) {
        h[0] = h[1] = h[2] = h[3] = 0;
        e = (u32)file_open(h, path, 3);
        if (!e || n == 1 || i == 3)                      /* a new file wipes out the old list: only when it is really not there */
            break;
        dly_tsk(20);
    }
    if (e) {                                             /* first photo, or another card */
        missed += whole_file(path, line, LINE) != 1;
        return;
    }
    res[0] = res[1] = 0;
    api_write(h, line, LINE, res);
    missed += (res[0] & 9) || h[3] != LINE;
    file_close(h);
}

/* save task: a photo's file has been closed.  RAW alone does not come during a roll, so every photo has one JPEG file, and that one counts; behind a file
 * that failed the save task leaves out the others of this photo. */
void roll_closed(u32 ok, u32 jpg)
{
    u32 n = 0, k, f = 0;
    if (!owed || (ok && !jpg))
        return;
    if (!ok) {                                           /* nothing on the card: this film is still there */
        dis_dsp();
        owed--;
        if (roll_taken())                                /* also of a roll that was cancelled in the meantime */
            ROLL = roll_on() ? (ROLL & ~0xFF03u) | (roll_taken() - 1) << 8 | READY : ROLL - 0x100;
        ena_dsp();
        dirty = 1;
        return;
    }
    for (k = 0; k < 3; k++)
        f = 10 * f + (u32)(FOLDER[k] - '0');
    for (k = 4; k < 8; k++)
        n = 10 * n + (u32)(FILENAME[k] - '0');
    ROLL_LAST = f << 16 | n;
    dis_dsp();
    owed--;
    k = roll_taken() - owed;                             /* its place in the roll */
    ena_dsp();
    dirty = 1;
    list(k);
}

/* worker task, the module has just been loaded: was the battery taken out before the count went to the flash?  The last line of the list says which
 * photo it was; a damaged or foreign file says nothing. */
void roll_catch_up(void)
{
    char path[24], line[LINE];
    u32 h[4], r[2], n;
    owed = 0;
    if (!roll_on() || MEM32(CARD_READY) != 1)
        return;
    list_name(path);
    h[0] = h[1] = h[2] = h[3] = 0;
    if (file_open(h, path, 0))
        return;
    n = file_size(h) / LINE;
    if (n) {
        h[1] = (n - 1) * LINE, h[2] = 0;
        file_seek(h, 0, r);
        n = file_read(h, line, LINE) || h[3] != LINE || line[8] != '\\' || line[17] != '.' || line[24] != '/' ? 0 :
            10u * (u32)(line[22] - '0') + (u32)(line[23] - '0');
    }
    file_close(h);
    if (n > roll_taken() && n <= roll_size()) {
        change(0xFF03, n << 8 | (n == roll_size() ? FULL : EXPOSED));
        keep();
    }
}

u32 roll_line(u32 n, char *path)
{
    char list_of[24], line[LINE];
    u32 h[4], r[2], k;
    list_name(list_of);
    h[0] = h[1] = h[2] = h[3] = 0;
    if (file_open(h, list_of, 0))
        return 0;
    h[1] = n * LINE, h[2] = 0;
    file_seek(h, 0, r);
    k = !file_read(h, line, LINE) && h[3] == LINE && line[8] == '\\' && line[17] == '.';
    file_close(h);
    if (!k)
        return 0;
    for (k = 0; k < 6; k++)
        path[k] = "\\DCIM\\"[k];
    for (; k < 27; k++)
        path[k] = line[k - 6];
    path[27] = 0;
    path[28] = line[22], path[29] = line[23];
    return 1;
}
