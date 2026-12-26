#ifndef MTA_DEV_H
#define MTA_DEV_H

#include <stdint.h>

/* Runtime developer/USB/HDMI settings (zero-initialized in .bss):
 *   dev_usb_mode:  0 = MSC (U盘, r0=4), 1 = UVC Webcam (摄像头, r0=8), 2 = PTP Debug (r0=5), 3 = Vendor USB Debug (r0=0x0D)
 *   dev_hdmi_live: 0 = Official HDMI behaviour, 1 = Suppress forced playback switch on HDMI plug-in */
extern volatile uint32_t dev_usb_mode;
extern volatile uint32_t dev_hdmi_live;
extern volatile uint32_t dev_keep_wifi;

/* Hook veneer for 0x000B4D14 (bl 0x2fe0e8) */
extern void usb_mode_v(void);

/* Hook veneer for 0x000B1958 (ldrb r0, [r3, #0xc]) */
extern void usb_sel_v(void);

/* Non-blocking USB plug/unplug hooks (0x000B1C40 / 0x000B1CC8) & USB UI callback (0x00150AAC) */
void usb_plug_v(uint32_t arg);
void usb_unplug_v(uint32_t arg);
extern void usb_ui_v(void);
extern void usb_1d00_v(void);
extern void usb_pgsw_v(void);
extern void usb_banner_v(void);
void dev_wifi_stop_guard(void);
void dev_wifi_sess_guard(void);
int dev_uvc_ep0_hook(const uint8_t *setup, uint8_t *buf);
void dev_uvc_cfgdesc_hook(uint8_t *buf, uint32_t *out_len, uint32_t desc_type);
int dev_usb_setup_hook(uint8_t *s);
int dev_uvc_tx_hook(void *buf, uint32_t len);

/* Directly launch non-blocking USB modes (UVC=8, PTP=5, Vendor Debug=0x0D) */
void dev_start_usb_nb(void);
void dev_start_uvc_live(void);
uint32_t dev_uvc_is_nonblock(void);

/* Apply dev_usb_mode to firmware's official USB mode selector byte 0xC1401178 */
void dev_apply_usb_mode(void);

/* Called from pages.c photo_msg() when HAVE_MTA is enabled. */
uint32_t dev_photo_msg_filter(uint32_t id);

/* Called from serve.c request() when HAVE_MTA is enabled.
 * Handles /log, /extlog, /status, /mta, /uvc, /usb, /hdmi, and /up (checksum-verified M1PLUS.BIN OTA).
 * Returns 1 if handled, 0 to fall through. */
int32_t dev_http_request(uint32_t handle, const char *uri);

/* Unified SD-card diagnostic logger (\EXT.LOG + /extlog) */
void dev_log_begin(const char *tag);
void dev_log_str(const char *s);
void dev_log_sstr(const char *s, uint32_t max_len);
void dev_log_u32(uint32_t v);
void dev_log_s32(int32_t v);
void dev_log_hex(uint32_t v);
void dev_log_end(int urgent);
void dev_log_line(const char *tag, const char *msg, int urgent);
const void *dev_log_ptr(void);
uint32_t dev_log_size(void);
int dev_sd_append_log(const char *path, const void *data, uint32_t len);

/* Periodic Wi-Fi / CPU2 / MTA state monitor & async \EXT.LOG SD flusher (called from mta_tick) */
void dev_diag_tick(void);

#endif
