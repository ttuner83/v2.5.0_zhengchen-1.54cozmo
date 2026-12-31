from pathlib import Path
import sys

root = Path(sys.argv[1])
cc = root / "main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
s = cc.read_text(encoding="utf-8")

def once(old, new, label):
    global s
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, got {count}")
    s = s.replace(old, new, 1)

# Use the native ESP Player HLS pipeline instead of manually submitting demuxed
# frames. This lets the player own SPS/PPS parsing, A/V queues and synchronization.
old = '''    if (IsHlsUrl(url)) {
        if (!StartHlsChannel(index)) {
            ESP_LOGE(TAG, "Could not start A/V HLS extractor path");
            display_->SetExclusiveOverlayMode(false);
            active_.store(false);
            return false;
        }
        return true;
    }
'''
new = '''    // HLS is handled by ESP Player's native network pipeline. The previous
    // manual extractor -> fill:/// path could submit incomplete H.264 NAL units
    // before SPS/PPS were available and starve audio while video submit blocked.
'''
once(old, new, "switch HLS to native player pipeline")

# Configure larger network and demux buffers before any playback run.
old = '''        if (esp_player_init(&cfg, &player_) != ESP_PLAYER_ERR_OK) goto fail;
        if (esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV) != ESP_PLAYER_ERR_OK) goto fail;
        esp_player_set_event_cb(player_, PlayerEvent, this);'''
new = '''        if (esp_player_init(&cfg, &player_) != ESP_PLAYER_ERR_OK) goto fail;
        esp_player_buffer_config_t buffer_cfg{};
        buffer_cfg.extractor_pool_size = 512 * 1024;
        buffer_cfg.audio_render_frame_ms = 40;
        buffer_cfg.http_read_buf_size = 128 * 1024;
        buffer_cfg.prebuffer_resume_ms = 1500;
        buffer_cfg.rebuffer_enter_ms = 500;
        buffer_cfg.rebuffer_resume_ms = 1800;
        buffer_cfg.rebuffer_grace_ms = 1200;
        if (esp_player_set_buffer_config(player_, &buffer_cfg) != ESP_PLAYER_ERR_OK) goto fail;
        if (esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV) != ESP_PLAYER_ERR_OK) goto fail;
        esp_player_set_event_cb(player_, PlayerEvent, this);'''
once(old, new, "configure ESP Player network and A/V buffers")

# Seed a few low-resolution Russian public HLS candidates without replacing
# channels already stored by the user. Avoid duplicates by exact URL.
old = '''    LoadStoredChannels();
}'''
new = '''    LoadStoredChannels();
    const Channel candidates[] = {
        {"Россия 24 (360p, тест)", "http://tv-online.gtrkchita.ru:8080/hls/r24-chita_360p.m3u8"},
        {"Россия 1 (360p, тест)", "http://tv-online.gtrkchita.ru:8080/hls/r1-chita_360p.m3u8"},
        {"ТАСС (480p, тест)", "https://tass-hls.servicecdn.ru/httpstreamer/tass-loop-main.stream_480p/playlist.m3u8"},
    };
    for (const auto& candidate : candidates) {
        const bool exists = std::any_of(channels_.begin(), channels_.end(), [&](const Channel& c) {
            return c.url == candidate.url;
        });
        if (!exists && channels_.size() < kMaxChannels) AddChannel(candidate.name, candidate.url);
    }
}'''
once(old, new, "add Russian low-resolution test channels")

cc.write_text(s, encoding="utf-8")
print("Applied v175: native HLS player path, larger network/A-V buffers, non-destructive Russian test channels")
