#ifndef MTA_UI_H
#define MTA_UI_H

#include <stdint.h>

/* MTA runtime status (shared with camera UI screen) */
struct mta_status {
    volatile uint32_t state;       /* 0 idle, 1 scanning, 2 starting_ap, 3 waiting_wifi, 4 serving, 5 done, 6 error */
    volatile uint32_t mode;        /* 0 latest 1, 1 latest 5, 2 latest 10 */
    volatile uint32_t dev_count;
    volatile uint32_t mta_count;
    volatile uint32_t sent_bytes;
    volatile uint32_t total_bytes;
    volatile uint32_t file_count;
    volatile int32_t  err;
};

extern struct mta_status mta_st;

void mta_start_scan(void);
void mta_start_send(uint32_t mode, uint32_t dev_idx);
void mta_start_send_dev(uint32_t mode, uint32_t dev_idx);
void mta_set_target_file(const char *path);
int  mta_get_dev_label(uint32_t idx, char *out, int cap);
void mta_stop(void);
void mta_close_session(void);
void mta_tick(uint32_t restarted); /* called from pages_tick() on GUI/main task */
void mta_step(void);               /* short non-blocking slices in worker task */
const void *mta_log_ptr(void);
uint32_t    mta_log_size(void);

#endif
