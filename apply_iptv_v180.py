#!/usr/bin/env python3
"""IPTV v180: safer HLS priming, measured buffering, HTTP TS format hint and diagnostics."""
from pathlib import Path
import sys
root=Path(sys.argv[1]); cc=root/"main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
s=cc.read_text(encoding="utf-8")
def once(old,new,label):
 global s
 n=s.count(old)
 if n!=1: raise SystemExit(f"{label}: expected one match, got {n}")
 s=s.replace(old,new,1)
once('#include "esp_wifi.h"\n','#include "esp_wifi.h"\n#include "esp_system.h"\n#include "esp_heap_caps.h"\n',"heap diagnostics includes")
once("""constexpr uint32_t kHlsExtractorPoolSize = 256 * 1024;
constexpr uint32_t kHlsHttpReadBufferSize = 64 * 1024;""","""// Bounded read-ahead: absorb Wi-Fi jitter without starving internal heap.
constexpr uint32_t kHlsExtractorPoolSize = 384 * 1024;
constexpr uint32_t kHlsHttpReadBufferSize = 128 * 1024;
void LogIptvHeap(const char* stage) {
    ESP_LOGI(TAG, "IPTV memory [%s]: free=%lu min=%lu internal=%lu psram=%lu",
             stage, static_cast<unsigned long>(esp_get_free_heap_size()),
             static_cast<unsigned long>(esp_get_minimum_free_heap_size()),
             static_cast<unsigned long>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL)),
             static_cast<unsigned long>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)));
}""","owned HLS buffers and heap logger")
once("""    g_tv_volume.store(volume_.load());
    // Seed a small built-in catalogue; user playlists can replace it at any time.""","""    g_tv_volume.store(volume_.load());
    ESP_LOGW(TAG, "IPTV boot diagnostics: reset_reason=%d", static_cast<int>(esp_reset_reason()));
    LogIptvHeap("constructor");
    // Seed a small built-in catalogue; user playlists can replace it at any time.""","boot reset diagnostics")
once("""        buffer_cfg.extractor_pool_size = 1024 * 1024;
        buffer_cfg.audio_render_frame_ms = 40;
        buffer_cfg.http_read_buf_size = 512 * 1024;
        buffer_cfg.prebuffer_resume_ms = 2500;
        buffer_cfg.rebuffer_enter_ms = 1000;
        buffer_cfg.rebuffer_resume_ms = 3000;
        buffer_cfg.rebuffer_grace_ms = 2500;""","""        buffer_cfg.extractor_pool_size = 768 * 1024;
        buffer_cfg.audio_render_frame_ms = 60;
        buffer_cfg.http_read_buf_size = 768 * 1024;
        buffer_cfg.prebuffer_resume_ms = 3500;
        buffer_cfg.rebuffer_enter_ms = 1500;
        buffer_cfg.rebuffer_resume_ms = 4000;
        buffer_cfg.rebuffer_grace_ms = 4000;""","player buffering")
once("""    if (player_) return true;
    auto* codec = Board::GetInstance().GetAudioCodec();""","""    if (player_) return true;
    LogIptvHeap("before-player-init");
    auto* codec = Board::GetInstance().GetAudioCodec();""","heap before init")
once("""    return true;
fail:
    ESP_LOGE(TAG, "IPTV player initialization failed at: %s", init_step);""","""    LogIptvHeap("after-player-init");
    return true;
fail:
    LogIptvHeap("player-init-failed");
    ESP_LOGE(TAG, "IPTV player initialization failed at: %s", init_step);""","heap after init")
once("""    ret = esp_extractor_parse_stream(extractor);
    if (ret != ESP_EXTRACTOR_ERR_OK) {
        ESP_LOGE(TAG, "HLS stream parse failed: %d", static_cast<int>(ret));
        esp_extractor_close(extractor);
        esp_hls_extractor_io_cfg_deinit(cfg);
        return false;
    }

    uint16_t audio_count = 0;""","""    ret = esp_extractor_parse_stream(extractor);
    if (ret != ESP_EXTRACTOR_ERR_OK) {
        ESP_LOGE(TAG, "HLS stream parse failed: %d", static_cast<int>(ret));
        esp_extractor_close(extractor);
        esp_hls_extractor_io_cfg_deinit(cfg);
        return false;
    }

    // Some live playlists expose PMT/track metadata only after the first TS
    // segment yields a media frame. Prime the extractor before querying tracks.
    esp_extractor_frame_info_t probe_frame{};
    bool probe_ready = false;
    for (uint32_t waited_ms = 0; waited_ms < 15000; waited_ms += 20) {
        ret = esp_extractor_read_frame(extractor, &probe_frame);
        if (ret == ESP_EXTRACTOR_ERR_OK) {
            probe_ready = true;
            ESP_LOGI(TAG, "HLS probe frame: stream=%d bytes=%lu pts=%lld",
                     static_cast<int>(probe_frame.stream_type),
                     static_cast<unsigned long>(probe_frame.frame_size),
                     static_cast<long long>(probe_frame.pts));
            break;
        }
        if (ret == ESP_EXTRACTOR_ERR_WAITING_OUTPUT) { vTaskDelay(pdMS_TO_TICKS(20)); continue; }
        if (ret == ESP_EXTRACTOR_ERR_SKIPPED) continue;
        ESP_LOGE(TAG, "HLS probe frame failed: %d", static_cast<int>(ret));
        break;
    }
    if (!probe_ready) {
        ESP_LOGE(TAG, "HLS did not produce a media frame within 15 seconds");
        esp_extractor_close(extractor);
        esp_hls_extractor_io_cfg_deinit(cfg);
        return false;
    }
    // Discard the probe frame; it has served its purpose of priming PMT discovery.
    esp_extractor_release_frame(extractor, &probe_frame);

    uint16_t audio_count = 0;""","prime HLS track discovery")
once("""    if (validate_format) {
        const bool audio_changed""","""    LogIptvHeap(validate_format ? "hls-reconnect-metadata" : "hls-metadata-ready");
    if (validate_format) {
        const bool audio_changed""","HLS metadata memory")
once("""void ZhengchenIptv::HlsReaderLoop() {
    unsigned reconnects = 0;
    uint32_t audio_frames = 0;
    uint32_t video_frames = 0;""","""void ZhengchenIptv::HlsReaderLoop() {
    unsigned reconnects = 0;
    uint32_t audio_frames = 0;
    uint32_t video_frames = 0;
    uint32_t last_heap_log_ms = 0;
    LogIptvHeap("hls-reader-start");""","HLS reader memory")
once("""        const esp_extractor_err_t read_ret = esp_extractor_read_frame(extractor, &frame);
        if (read_ret == ESP_EXTRACTOR_ERR_OK) {""","""        const esp_extractor_err_t read_ret = esp_extractor_read_frame(extractor, &frame);
        const uint32_t now_ms = static_cast<uint32_t>(esp_log_timestamp());
        if (now_ms - last_heap_log_ms >= 10000) {
            LogIptvHeap("hls-reader-running");
            last_heap_log_ms = now_ms;
        }
        if (read_ret == ESP_EXTRACTOR_ERR_OK) {""","periodic HLS memory")
once("""                ESP_LOGE(TAG, "HLS frame submit failed: %d", static_cast<int>(submit_ret));
                break;""","""                ESP_LOGE(TAG, "HLS frame submit failed: %d (audio=%lu video=%lu)",
                         static_cast<int>(submit_ret), static_cast<unsigned long>(audio_frames),
                         static_cast<unsigned long>(video_frames));
                LogIptvHeap("hls-submit-failed");
                break;""","HLS submit diagnostics")
once("""        ESP_LOGW(TAG, "HLS read failed: %d; reconnect attempt %u", static_cast<int>(read_ret), reconnects + 1);""","""        ESP_LOGW(TAG, "HLS read failed: %d; reconnect attempt %u (audio=%lu video=%lu)",
                 static_cast<int>(read_ret), reconnects + 1,
                 static_cast<unsigned long>(audio_frames), static_cast<unsigned long>(video_frames));
        LogIptvHeap("hls-read-failed");""","HLS read diagnostics")
once("""    const std::string& channel_name = channels_[index].name;
    const bool native_input = channel_name.rfind("[NATIVE]", 0) == 0 || channel_name.rfind("[HTTP]", 0) == 0;""","""    LogIptvHeap("before-channel-start");
    const std::string& channel_name = channels_[index].name;
    const bool native_input = channel_name.rfind("[NATIVE]", 0) == 0 || channel_name.rfind("[HTTP]", 0) == 0;""","channel start memory")
once("""        const bool direct_http = channel_name.rfind("[HTTP]", 0) == 0;
        ESP_LOGI(TAG, "IPTV method=%s channel=%d name=%s url=%s",
                 direct_http ? "C_DIRECT_HTTP_AUTO" : "B_NATIVE_HLS", index,
                 channel_name.c_str(), channels_[index].url.c_str());
        const esp_player_err_t mask_ret = esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV);
        const esp_player_err_t url_ret = mask_ret == ESP_PLAYER_ERR_OK
            ? esp_player_set_url(player_, channels_[index].url.c_str()) : mask_ret;""","""        const bool direct_http = channel_name.rfind("[HTTP]", 0) == 0;
        std::string player_url = channels_[index].url;
        if (direct_http) {
            // ESP Player selects the demuxer from the URI extension. A bare
            // host:port was misread as the invalid extension ".mx:9004".
            // Preserve the origin path and add a TS hint in the query string.
            const size_t query = player_url.find('?');
            const size_t authority = player_url.find("://") + 3;
            const size_t slash = player_url.find('/', authority);
            const size_t path_start = slash == std::string::npos ? player_url.size() : slash;
            const size_t path_end = player_url.find_first_of("?#");
            const size_t path_len = (path_end == std::string::npos ? player_url.size() : path_end) - path_start;
            const std::string path = player_url.substr(path_start, path_len);
            const size_t dot = path.find_last_of('.');
            const bool has_extension = dot != std::string::npos &&
                (path.find_last_of('/') == std::string::npos || dot > path.find_last_of('/'));
            if (!has_extension)
                player_url += (query == std::string::npos ? "?" : "&") + std::string("__xiaozhi_format=.ts");
        }
        ESP_LOGI(TAG, "IPTV method=%s channel=%d name=%s url=%s player_url=%s",
                 direct_http ? "C_DIRECT_HTTP_AUTO" : "B_NATIVE_HLS", index,
                 channel_name.c_str(), channels_[index].url.c_str(), player_url.c_str());
        const esp_player_err_t mask_ret = esp_player_set_av_mask(player_, ESP_PLAYER_MASK_AV);
        const esp_player_err_t url_ret = mask_ret == ESP_PLAYER_ERR_OK
            ? esp_player_set_url(player_, player_url.c_str()) : mask_ret;""","direct HTTP TS format hint")
once("""        SetUi(true, direct_http ? "Проверка HTTP/auto…" : "Подключение native HLS…");
        return true;""","""        SetUi(true, direct_http ? "Проверка HTTP/TS…" : "Подключение native HLS…");
        LogIptvHeap("native-channel-started");
        return true;""","native start diagnostics")
once("""        ESP_LOGE(TAG, "Owned HLS reader failed to start for channel %d", index);""","""        ESP_LOGE(TAG, "Owned HLS reader failed to start for channel %d", index);
        LogIptvHeap("owned-hls-start-failed");""","owned HLS failure diagnostics")
once("""    ZhengchenWebRadio::UpdateWifiPowerSave();
    return true;
}

bool ZhengchenIptv::PlayFirst()""","""    ZhengchenWebRadio::UpdateWifiPowerSave();
    LogIptvHeap("owned-hls-started");
    return true;
}

bool ZhengchenIptv::PlayFirst()""","owned HLS start diagnostics")
cc.write_text(s,encoding="utf-8")
print("Applied IPTV v180: HLS priming, bounded read-ahead, direct-TS URI hint and reset/heap diagnostics")
