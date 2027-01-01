#!/usr/bin/env python3
from pathlib import Path
import sys
root=Path(sys.argv[1])
cc=root/"main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
s=cc.read_text(encoding="utf-8")
def once(old,new,label):
 global s
 n=s.count(old)
 if n!=1: raise SystemExit(f"{label}: expected one match, got {n}")
 s=s.replace(old,new,1)
once('#include "esp_extractor_defaults.h"',
     '#include "esp_extractor_defaults.h"\n#if !CONFIG_TS_EXTRACTOR_SUPPORT || !CONFIG_AUDIO_ES_EXTRACTOR_SUPPORT\n#error "IPTV HLS requires TS and Audio-ES extractors enabled in Kconfig"\n#endif',
     "guard required HLS extractors")
start=s.index("    const Channel candidates[] = {")
end=s.index("    };",start)+len("    };")
s=s[:start]+r'''    const Channel candidates[] = {
        {"[EXT] Звезда HD — HLS/TS Extractor", "https://tvchannelstream1.tvzvezda.ru/cdn/tvzvezda/playlist_hdhigh.m3u8"},
        {"[EXT] Крым 24 — HLS/TS Extractor", "https://streaming.televizor-24-tochka.ru/live/28.m3u8"},
        {"[EXT] Мир HD — HLS/TS Extractor", "https://hls-mirtv.cdnvideo.ru/mirtv-parampublish/mirtv_2500/playlist.m3u8"},
        {"[EXT] Москва 24 — HLS/TS Extractor", "https://stream.smotrim.ru/hls/moscow_24/playlist_3.m3u8"},
        {"[EXT] НТВ — HLS/TS Extractor", "http://cdn.ntv.ru/ntv0/tracks-v3a1/mono.m3u8"},
        {"[EXT] ОТВ Екатеринбург — HLS/TS Extractor", "https://vd.obltv.ru/watch/air_hd.m3u8"},
        {"[EXT] Россия 1 HD — HLS/TS Extractor", "https://stream.smotrim.ru/hls2/russia_hd/playlist_6.m3u8"},
        {"[EXT] Союзный HD — HLS/TS Extractor", "http://souzny.mediacdn.ru/cdn/souzny/tracks-v1a1/mono.ts.m3u8"},
        {"[NATIVE] БСТ — native HLS", "http://bsttv.bonus-tv.ru/cdn/bst/playlist_sdhigh.m3u8"},
        {"[NATIVE] Вместе-РФ HD — native HLS", "https://cdn-01.bonus-tv.ru/vmesterf/playlist.m3u8"},
        {"[NATIVE] Первый канал HD — native HLS", "https://flussonic.mkpnet.ru/tv-6627128383f0f7a9/video.m3u8"},
        {"[NATIVE] Рен ТВ — native HLS", "http://185.23.80.23:8080/REN/index.m3u8"},
        {"[NATIVE] Россия 1 — native HLS", "http://109.207.243.18/2/index.m3u8"},
        {"[NATIVE] ТВ Центр — native HLS", "http://stitch.teletarget.ru/vintera/tvcsd/index.m3u8"},
        {"[HTTP] Беларусь РТР — direct HTTP/auto", "http://194.158.222.36:6105"},
        {"[HTTP] Миллет — direct HTTP/auto", "http://tv.ttk.mx:9021"},
        {"[HTTP] НТВ-Беларусь — direct HTTP/auto", "http://194.158.222.36:6106"},
        {"[HTTP] Пятый канал — direct HTTP/auto", "http://tv.ttk.mx:9004"},
        {"[HTTP] Рен ТВ HD — direct HTTP/auto", "http://91.205.196.18:8000/play/a016"},
        {"[HTTP] Симферополь 24 — direct HTTP/auto", "http://tv.ttk.mx:9180"},
    };''' + s[end:]
once('''    if (esp_extractor_register_default() != ESP_EXTRACTOR_ERR_OK) goto fail;
    init_step = "register HLS extractor";''',
'''    if (esp_extractor_register_default() != ESP_EXTRACTOR_ERR_OK) goto fail;
    ESP_LOGI(TAG, "Extractor registry: TS=%d Audio-ES=%d (registered by esp_extractor_register_default)",
             CONFIG_TS_EXTRACTOR_SUPPORT, CONFIG_AUDIO_ES_EXTRACTOR_SUPPORT);
    init_step = "register HLS extractor";''',"verify HLS dependency registration")
once('''    if (audio_count == 0 && video_count == 0) {
        ESP_LOGE(TAG, "HLS playlist contains no supported A/V tracks");''',
'''    ESP_LOGI(TAG, "HLS track discovery: audio_ret=%d audio=%u video_ret=%d video=%u",
             static_cast<int>(audio_num_ret), static_cast<unsigned>(audio_count),
             static_cast<int>(video_num_ret), static_cast<unsigned>(video_count));
    if (audio_count == 0 && video_count == 0) {
        ESP_LOGE(TAG, "HLS playlist contains no supported A/V tracks (audio_ret=%d video_ret=%d)",
                 static_cast<int>(audio_num_ret), static_cast<int>(video_num_ret));''',"diagnose HLS track discovery")
once('''    ESP_LOGI(TAG, "Starting IPTV through owned HLS extractor/reader (no native ESP_PLAYER HLS IO)");
    if (!StartHlsChannel(index)) {''',
'''    const std::string& channel_name = channels_[index].name;
    const bool native_input = channel_name.rfind("[NATIVE]", 0) == 0 || channel_name.rfind("[HTTP]", 0) == 0;
    if (native_input) {
        const bool direct_http = channel_name.rfind("[HTTP]", 0) == 0;
        ESP_LOGI(TAG, "IPTV method=%s channel=%d name=%s url=%s",
                 direct_http ? "C_DIRECT_HTTP_AUTO" : "B_NATIVE_HLS", index,
                 channel_name.c_str(), channels_[index].url.c_str());
        const esp_player_err_t mask_ret = esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV);
        const esp_player_err_t url_ret = mask_ret == ESP_PLAYER_ERR_OK
            ? esp_player_set_url(player_, channels_[index].url.c_str()) : mask_ret;
        const esp_player_err_t run_ret = url_ret == ESP_PLAYER_ERR_OK ? esp_player_run(player_) : url_ret;
        if (run_ret != ESP_PLAYER_ERR_OK) {
            ESP_LOGE(TAG, "Native input start failed: mask=%d url=%d run=%d",
                     static_cast<int>(mask_ret), static_cast<int>(url_ret), static_cast<int>(run_ret));
            Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
            ZhengchenWebRadio::UpdateWifiPowerSave();
            SetUi(true, "Ошибка native-потока");
            return false;
        }
        current_channel_ = index;
        volume_.store(std::clamp(volume_.load(), 0, 100));
        g_tv_volume.store(volume_.load());
        display_->SetExclusiveOverlayMode(true);
        active_.store(true);
        SetUi(true, direct_http ? "Проверка HTTP/auto…" : "Подключение native HLS…");
        return true;
    }
    ESP_LOGI(TAG, "IPTV method=A_HLS_EXTRACTOR_TS channel=%d name=%s url=%s",
             index, channel_name.c_str(), channels_[index].url.c_str());
    if (!StartHlsChannel(index)) {''',"route native and extractor methods")
once('''void ZhengchenIptv::HlsReaderLoop() {
    unsigned reconnects = 0;''',
'''void ZhengchenIptv::HlsReaderLoop() {
    unsigned reconnects = 0;
    uint32_t audio_frames = 0;
    uint32_t video_frames = 0;''',"initialize HLS frame counters")
once('''            esp_player_frame_t input{};
            input.track_type = frame.stream_type == ESP_EXTRACTOR_STREAM_TYPE_AUDIO
                ? ESP_PLAYER_TRACK_TYPE_AUDIO : ESP_PLAYER_TRACK_TYPE_VIDEO;''',
'''            const bool audio_frame = frame.stream_type == ESP_EXTRACTOR_STREAM_TYPE_AUDIO;
            if (audio_frame && audio_frames < 3) {
                ESP_LOGI(TAG, "A_HLS_EXTRACTOR audio frame #%lu bytes=%lu pts=%llu",
                         static_cast<unsigned long>(audio_frames + 1),
                         static_cast<unsigned long>(frame.frame_size),
                         static_cast<unsigned long long>(frame.pts));
            } else if (!audio_frame && video_frames < 3) {
                ESP_LOGI(TAG, "A_HLS_EXTRACTOR video frame #%lu bytes=%lu pts=%llu",
                         static_cast<unsigned long>(video_frames + 1),
                         static_cast<unsigned long>(frame.frame_size),
                         static_cast<unsigned long long>(frame.pts));
            }
            if (audio_frame) ++audio_frames; else ++video_frames;
            esp_player_frame_t input{};
            input.track_type = audio_frame ? ESP_PLAYER_TRACK_TYPE_AUDIO : ESP_PLAYER_TRACK_TYPE_VIDEO;''',"log first extracted frames")
once('''    hls_reader_done_.store(true);
}

bool ZhengchenIptv::StopHlsReaderAndWait''',
'''    ESP_LOGI(TAG, "A_HLS_EXTRACTOR reader ended: audio_frames=%lu video_frames=%lu",
             static_cast<unsigned long>(audio_frames), static_cast<unsigned long>(video_frames));
    hls_reader_done_.store(true);
}

bool ZhengchenIptv::StopHlsReaderAndWait''',"log extracted frame totals")
cc.write_text(s,encoding="utf-8")
sdk=root/"sdkconfig.defaults.esp32s3"
t=sdk.read_text(encoding="utf-8")
marker="# IPTV v179: required HLS demux dependencies\n"
if marker not in t:
 t += "\n"+marker+"CONFIG_TS_EXTRACTOR_SUPPORT=y\nCONFIG_AUDIO_ES_EXTRACTOR_SUPPORT=y\n"
sdk.write_text(t,encoding="utf-8")
print("Applied IPTV v179 Loganet A/B/C test methods")
