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

# Delegate HLS demuxing, SPS/PPS handling and A/V queueing to ESP Player.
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

# Give live streams more read-ahead and demux headroom; preserve RAM headroom
# by using moderate values rather than allocating multi-megabyte buffers.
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

# Additional public HLS candidates. The community playlist is only a source
# catalogue: availability, codec, resolution and redistribution rights are not
# guaranteed. Every entry is visibly marked as a test candidate.
old = '''    LoadStoredChannels();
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
new = '''    LoadStoredChannels();
    const Channel candidates[] = {
        {"Россия 1 (HLS, тест)", "https://live.smotrim.ru/vgtrk/0/russia1-hd/index.m3u8"},
        {"Россия-Культура (HLS, тест)", "https://live.smotrim.ru/vgtrk/0/kultura-hd/index.m3u8"},
        {"Россия-24 720p (HLS, тест)", "https://vgtrkregion-reg.cdnvideo.ru/vgtrk/0/russia24-hd/720p.m3u8"},
        {"Матч ТВ (HLS, тест)", "https://streaming.televizor-24-tochka.ru/live/6.m3u8"},
        {"НТВ (HLS, тест)", "http://ott-cdn.ucom.am/s17/index.m3u8"},
        {"Пятый канал (HLS, тест)", "https://streaming.televizor-24-tochka.ru/live/8.m3u8"},
        {"Карусель (HLS, тест)", "https://streaming102.interskytech.com/live/232.m3u8"},
        {"ОТР (HLS, тест)", "https://streaming.televizor-24-tochka.ru/live/12.m3u8"},
        {"ТВ Центр (HLS, тест)", "http://ott-cdn.ucom.am/s54/index.m3u8"},
        {"РЕН ТВ (HLS, тест)", "https://streaming.televizor-24-tochka.ru/live/14.m3u8"},
        {"Спас (HLS, тест)", "https://spas.mediacdn.ru/cdn/spas/playlist.m3u8"},
        {"СТС (HLS, тест)", "http://ott-cdn.ucom.am/s52/04.m3u8"},
        {"Домашний (HLS, тест)", "http://ott-cdn.ucom.am/s88/index.m3u8"},
        {"ТВ-3 (HLS, тест)", "https://streaming.televizor-24-tochka.ru/live/18.m3u8"},
        {"Пятница! (HLS, тест)", "https://streaming.televizor-24-tochka.ru/live/19.m3u8"},
        {"Звезда (HLS, тест)", "https://tvchannelstream1.tvzvezda.ru/cdn/tvzvezda/playlist.m3u8"},
        {"Мир (HLS, тест)", "http://hls.mirtv.cdnvideo.ru/mirtv-parampublish/mirtv_2500/playlist.m3u8"},
        {"ТНТ (HLS, тест)", "http://ott-cdn.ucom.am/s19/index.m3u8"},
        {"Муз-ТВ (HLS, тест)", "https://streaming102.interskytech.com/live/618.m3u8"},
        {"РБК (HLS, тест)", "http://92.50.128.180/utv/1358/index.m3u8"},
        {"RT Д Русский (HLS, тест)", "https://hls.rt.com/hls/rtdru.m3u8"},
        {"CGTN Русский (HLS, тест)", "https://news.cgtn.com/resource/live/russian/cgtn-r.m3u8"},
        {"Че (HLS, тест)", "https://cdn4.skygo.mn/live/disk1/Che/HLSv3-FTA/Che.m3u8"},
        {"Архыз 24 (HLS, тест)", "https://live.mediacdn.ru/sr1/arhis24/playlist_hdhigh.m3u8"},
        {"Астрахань 24 (HLS, тест)", "https://streaming.astrakhan.ru/astrakhan24/playlist.m3u8"},
        {"Башкортостан 24 (HLS, тест)", "https://vgtrkregion-reg.cdnvideo.ru/vgtrk/ufa/bashkortostan24-hd/index.m3u8"},
        {"Белгород 24 (HLS, тест)", "http://belnovosti.cdn.easyhoster.ru:8080/stream.m3u8"},
        {"Ветта 24 (HLS, тест)", "http://serv24.vintera.tv:8081/vetta/vetta_office/playlist.m3u8"},
    };
    bool added = false;
    for (const auto& candidate : candidates) {
        const bool exists = std::any_of(channels_.begin(), channels_.end(), [&](const Channel& c) {
            return c.url == candidate.url;
        });
        if (!exists && channels_.size() < kMaxChannels) {
            channels_.push_back(candidate);
            added = true;
        }
    }
    // Persist the entire seed set once, not one flash erase/write per channel.
    if (added && !SaveStoredChannels()) {
        ESP_LOGW(TAG, "Could not persist built-in IPTV test candidates");
    }
}'''
once(old, new, "expand Russian IPTV test candidates")

cc.write_text(s, encoding="utf-8")
print("Applied IPTV v176: native HLS, tuned network buffers, 27 non-destructive Russian HLS candidates")
