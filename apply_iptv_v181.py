#!/usr/bin/env python3
"""IPTV v181: SD comparison channels and less aggressive, audio-priority network buffering."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
cc=root/"main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
s=cc.read_text(encoding="utf-8")
def once(old,new,label):
    global s
    n=s.count(old)
    if n!=1:
        raise SystemExit(f"{label}: expected one match, got {n}")
    s=s.replace(old,new,1)

once("""    };
    for (const auto& candidate : candidates) {""","""    };
    // Matched SD sources for a controlled A/B comparison. The same URLs are
    // offered through the owned TS/HLS extractor and ESP Player native HLS.
    const Channel sd_candidates[] = {
        {"[EXT][SD576] 2x2 — extractor A", "http://176.118.197.101/2x2/index.m3u8"},
        {"[EXT][SD576] Пятый канал — extractor A", "http://31.148.5.241/kanal_5/index.m3u8"},
        {"[EXT][SD576] СТС — extractor A", "http://31.148.5.241/kanal_13/index.m3u8"},
        {"[EXT][SD576] ТНТ — extractor A", "http://31.148.5.241/kanal_19/index.m3u8"},
        {"[EXT][SD576] ТВ-3 — extractor A", "http://31.148.5.241/kanal_15/index.m3u8"},
        {"[EXT][SD576] ОТР — extractor A", "http://31.148.5.241/kanal_9/index.m3u8"},
        {"[EXT][SD576] Домашний — extractor A", "http://31.148.5.241/kanal_14/index.m3u8"},
        {"[EXT][SD576] Крым 24 — extractor A", "https://streaming.televizor-24-tochka.ru/live/28.m3u8"},
        {"[EXT][SD540] МИР +2 — extractor A", "http://hls.mirtv.cdnvideo.ru/mirtv-parampublish/mirtv2_2500/playlist.m3u8"},
        {"[EXT][SD576] НТВ +1 — extractor A", "https://cdn.ntv.ru/ntv1/playlist.m3u8"},
        {"[NATIVE][SD576] 2x2 — native HLS B", "http://176.118.197.101/2x2/index.m3u8"},
        {"[NATIVE][SD576] Пятый канал — native HLS B", "http://31.148.5.241/kanal_5/index.m3u8"},
        {"[NATIVE][SD576] СТС — native HLS B", "http://31.148.5.241/kanal_13/index.m3u8"},
        {"[NATIVE][SD576] ТНТ — native HLS B", "http://31.148.5.241/kanal_19/index.m3u8"},
        {"[NATIVE][SD576] ТВ-3 — native HLS B", "http://31.148.5.241/kanal_15/index.m3u8"},
        {"[NATIVE][SD576] ОТР — native HLS B", "http://31.148.5.241/kanal_9/index.m3u8"},
        {"[NATIVE][SD576] Домашний — native HLS B", "http://31.148.5.241/kanal_14/index.m3u8"},
        {"[NATIVE][SD576] Крым 24 — native HLS B", "https://streaming.televizor-24-tochka.ru/live/28.m3u8"},
        {"[NATIVE][SD540] МИР +2 — native HLS B", "http://hls.mirtv.cdnvideo.ru/mirtv-parampublish/mirtv2_2500/playlist.m3u8"},
        {"[NATIVE][SD576] НТВ +1 — native HLS B", "https://cdn.ntv.ru/ntv1/playlist.m3u8"},
    };
    for (const auto& candidate : candidates) {""","insert matched SD candidates")
once("""    for (const auto& candidate : candidates) {
        const bool exists = std::any_of(channels_.begin(), channels_.end(), [&](const Channel& item) {
            return item.url == candidate.url;
        });
        if (!exists && channels_.size() < kMaxChannels) channels_.push_back(candidate);
    }
}""","""    auto add_candidate = [&](const Channel& candidate) {
        const bool exists = std::any_of(channels_.begin(), channels_.end(), [&](const Channel& item) {
            return item.name == candidate.name;
        });
        if (!exists && channels_.size() < kMaxChannels) channels_.push_back(candidate);
    };
    for (const auto& candidate : candidates) add_candidate(candidate);
    for (const auto& candidate : sd_candidates) add_candidate(candidate);
}""","append SD comparison candidates")
once("""        buffer_cfg.extractor_pool_size = 768 * 1024;
        buffer_cfg.audio_render_frame_ms = 60;
        buffer_cfg.http_read_buf_size = 768 * 1024;
        buffer_cfg.prebuffer_resume_ms = 3500;
        buffer_cfg.rebuffer_enter_ms = 1500;
        buffer_cfg.rebuffer_resume_ms = 4000;
        buffer_cfg.rebuffer_grace_ms = 4000;""","""        // Keep read-ahead large enough for Wi-Fi jitter, but avoid 1.5 MB
        // combined pools that can squeeze decoder/Wi-Fi internal allocations.
        buffer_cfg.extractor_pool_size = 384 * 1024;
        buffer_cfg.audio_render_frame_ms = 40;
        buffer_cfg.http_read_buf_size = 256 * 1024;
        buffer_cfg.prebuffer_resume_ms = 1800;
        buffer_cfg.rebuffer_enter_ms = 700;
        buffer_cfg.rebuffer_resume_ms = 2200;
        buffer_cfg.rebuffer_grace_ms = 1800;""","right-size player buffers")
once("""        const esp_player_err_t mask_ret = esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV);
        const esp_player_err_t url_ret = mask_ret == ESP_PLAYER_ERR_OK
            ? esp_player_set_url(player_, player_url.c_str()) : mask_ret;""","""        const esp_player_err_t mask_ret = esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV);
        const esp_player_err_t sync_ret = mask_ret == ESP_PLAYER_ERR_OK
            ? esp_player_set_sync_mode(player_, ESP_PLAYER_SYNC_MODE_AUDIO) : mask_ret;
        const esp_player_err_t url_ret = sync_ret == ESP_PLAYER_ERR_OK
            ? esp_player_set_url(player_, player_url.c_str()) : sync_ret;""","audio-master synchronization")
once("""            ESP_LOGE(TAG, "Native input start failed: mask=%d url=%d run=%d",
                     static_cast<int>(mask_ret), static_cast<int>(url_ret), static_cast<int>(run_ret));""","""            ESP_LOGE(TAG, "Native input start failed: mask=%d sync=%d url=%d run=%d",
                     static_cast<int>(mask_ret), static_cast<int>(sync_ret),
                     static_cast<int>(url_ret), static_cast<int>(run_ret));""","native error detail")
once("""        SetUi(true, direct_http ? "Проверка HTTP/TS…" : "Подключение native HLS…");""","""        SetUi(true, direct_http ? "Direct HTTP: аудио/видео…" : "Подключение native HLS…");""","direct HTTP UI state")
cc.write_text(s,encoding="utf-8")
print("Applied IPTV v181: 20 matched SD A/B test entries, reduced memory pressure, audio-master A/V sync")
