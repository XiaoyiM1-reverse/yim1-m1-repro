#ifndef MTA_WIFI_H
#define MTA_WIFI_H

#include <stdint.h>

/* Yi M1 3.2-cn SoftAP helper (see notes/net_wifi.md). */
#define MTA_AP_SSID  "DIRECT-M1-YIM1"
#define MTA_AP_PSK   "12345678"
#define MTA_AP_IP    "192.168.0.10"

/* 0 = off, 1 = on (no phone), 2 = phone has DHCP address */
int  m1_wifi_state(void);
int  m1_wifi_is_stopping(void);
int  m1_wifi_start_ap(const char *ssid, const char *psk);
void m1_wifi_stop_ap(void);
void m1_wifi_get_mac_str(char out[18]);
int  m1_wifi_get_ver(char *out, int cap);
int  m1_wifi_install_cpu2_p2p_hook(void);
void m1_wifi_uninstall_cpu2_p2p_hook(void);
void m1_wifi_set_p2p_enable(int enable);
void m1_wifi_get_cpu2_p2p_status(uint32_t out[7]);
uint32_t m1_wifi_get_freq_mhz(void);

#endif
