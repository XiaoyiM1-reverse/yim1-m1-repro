# -*- coding: utf-8 -*-
"""Addresses of official functions (firmware 3.2-cn) for our C code, see src/f2/m1fw.h and the notes."""
SYM = dict(
    now_ms=0x191BF0, dly_tsk=0x1967EC, acre_tsk=0x2EAC, sta_tsk=0x312C,
    cur_frame=0x2E2270, frame_size=0x9BA70, hw_jpeg=0xFABF4, net_active=0x20D30, panorama=0xA1ADC, api_write=0x31535C, close_photo=0xF1EF8,
    photo_job=0x7F144, half_job=0x7EE8C, free_bytes=0xF3DCC,
    file_open=0xF06D0, file_size=0x1AC74, file_read=0x1ACAC, file_close=0x1AC3C, file_job=0x26C8C,
    dcache_clean=0x2C9C, dcache_drop=0x2CE8, icache_flush=0x2D40,
    ap_state=0x163A54, forbidden=0x14EBFC, card_state=0x14E780, ap_start=0x163858, ap_names=0x163620, http_send=0x24C54,
    fill_rect=0x14C108, draw_text=0x14D6D0, text_width=0x14D71C, draw_ascii=0x14D90C, ascii_width=0x14D8A8, wifi_state_text=0x185880,
    # places our veneers return to
    http_official=0x14F5B4, old_tap=0x370CF8)
