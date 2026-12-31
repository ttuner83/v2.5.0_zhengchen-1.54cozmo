from pathlib import Path
import sys

root = Path(sys.argv[1])
cc = root / "main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
hh = root / "main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.h"
s = cc.read_text(encoding="utf-8")
h = hh.read_text(encoding="utf-8")

def once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, got {count}")
    return text.replace(old, new, 1)

s = once(s, '#include "esp_ts_extractor.h"\n',
         '#include "esp_ts_extractor.h"\n#include "esp_audio_es_extractor.h"\n',
         "audio ES include")
s = once(s, '''    ts_registered_ = true;
    init_step = "register HLS extractor";''',
         '''    ts_registered_ = true;
    init_step = "register elementary audio extractor";
    if (esp_audio_es_extractor_register() != ESP_EXTRACTOR_ERR_OK) {
        ESP_LOGE(TAG, "Elementary audio extractor registration failed");
        esp_extractor_unregister_all();
        ts_registered_ = false;
        goto fail;
    }
    audio_es_registered_ = true;
    init_step = "register HLS extractor";''',
         "audio ES registration")
s = once(s, '''        esp_extractor_unregister_all();
        ts_registered_ = false;
        goto fail;''',
         '''        esp_extractor_unregister_all();
        ts_registered_ = false;
        audio_es_registered_ = false;
        goto fail;''',
         "HLS registration failure cleanup")
s = once(s, '''    if (hls_registered_) {
        esp_hls_extractor_unregister();
        hls_registered_ = false;
    }
    if (media_defaults_registered_) {''',
         '''    if (hls_registered_) {
        esp_hls_extractor_unregister();
        hls_registered_ = false;
    }
    if (audio_es_registered_) {
        esp_audio_es_extractor_unregister();
        audio_es_registered_ = false;
    }
    if (media_defaults_registered_) {''',
         "audio ES release")

# HLS metadata is not ready just because the .m3u8 was parsed. The official
# Espressif example reads the first media frame before querying track info.
old = '''    uint16_t audio_count = 0;
    uint16_t video_count = 0;
    const esp_extractor_err_t audio_num_ret = esp_extractor_get_stream_num(
        extractor, ESP_EXTRACTOR_STREAM_TYPE_AUDIO, &audio_count);'''
new = '''    esp_extractor_frame_info_t first_frame{};
    bool first_frame_valid = false;
    for (uint32_t waited_ms = 0; waited_ms < 15000; waited_ms += 20) {
        ret = esp_extractor_read_frame(extractor, &first_frame);
        if (ret == ESP_EXTRACTOR_ERR_OK) {
            first_frame_valid = true;
            ESP_LOGI(TAG, "HLS first media frame: stream=%d size=%lu pts=%lld",
                     static_cast<int>(first_frame.stream_type),
                     static_cast<unsigned long>(first_frame.frame_size),
                     static_cast<long long>(first_frame.pts));
            break;
        }
        if (ret == ESP_EXTRACTOR_ERR_WAITING_OUTPUT) {
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (ret == ESP_EXTRACTOR_ERR_SKIPPED) {
            continue;
        }
        ESP_LOGE(TAG, "HLS first TS frame read failed: %d", static_cast<int>(ret));
        break;
    }
    if (!first_frame_valid) {
        ESP_LOGE(TAG, "HLS did not produce an A/V frame within 15 seconds");
        esp_extractor_close(extractor);
        esp_hls_extractor_io_cfg_deinit(cfg);
        return false;
    }
    auto discard_first_frame = [&]() {
        if (first_frame_valid) {
            esp_extractor_release_frame(extractor, &first_frame);
            first_frame_valid = false;
        }
    };

    uint16_t audio_count = 0;
    uint16_t video_count = 0;
    const esp_extractor_err_t audio_num_ret = esp_extractor_get_stream_num(
        extractor, ESP_EXTRACTOR_STREAM_TYPE_AUDIO, &audio_count);'''
s = once(s, old, new, "prime first HLS frame")

# Every failure after priming must release the extractor-owned first frame.
start = s.index("    auto discard_first_frame = [&]()")
end = s.index("    {\n        std::lock_guard<std::mutex> lock(hls_handle_mutex_);", start)
region = s[start:end]
region = region.replace("        esp_extractor_close(extractor);", "        discard_first_frame();\n        esp_extractor_close(extractor);")
# First-frame timeout branch is before lambda and intentionally has no frame to release.
# Transfer ownership to the reader task only after all metadata checks succeeded.
needle = '''    {
        std::lock_guard<std::mutex> lock(hls_handle_mutex_);
        hls_cfg_ = cfg;'''
if region.count(needle) != 1:
    raise SystemExit("pending frame handoff: expected one target")
region = region.replace(needle, '''    hls_pending_frame_ = first_frame;
    hls_pending_frame_valid_ = true;
    first_frame_valid = false;
    {
        std::lock_guard<std::mutex> lock(hls_handle_mutex_);
        hls_cfg_ = cfg;''', 1)
s = s[:start] + region + s[end:]

# Close a pending primed frame before closing its owning extractor.
s = once(s, '''    if (extractor) esp_extractor_close(extractor);
    if (cfg) esp_hls_extractor_io_cfg_deinit(cfg);''',
         '''    if (extractor && hls_pending_frame_valid_) {
        esp_extractor_release_frame(extractor, &hls_pending_frame_);
        hls_pending_frame_ = {};
        hls_pending_frame_valid_ = false;
    }
    if (extractor) esp_extractor_close(extractor);
    if (cfg) esp_hls_extractor_io_cfg_deinit(cfg);''',
         "pending frame close")

s = once(s, '''        esp_extractor_frame_info_t frame{};
        const esp_extractor_err_t read_ret = esp_extractor_read_frame(extractor, &frame);''',
         '''        esp_extractor_frame_info_t frame{};
        esp_extractor_err_t read_ret = ESP_EXTRACTOR_ERR_WAITING_OUTPUT;
        if (hls_pending_frame_valid_) {
            frame = hls_pending_frame_;
            hls_pending_frame_ = {};
            hls_pending_frame_valid_ = false;
            read_ret = ESP_EXTRACTOR_ERR_OK;
        } else {
            read_ret = esp_extractor_read_frame(extractor, &frame);
        }''',
         "reader consumes primed frame")

h = once(h, '#include "esp_player.h"\n',
         '#include "esp_player.h"\n#include "esp_extractor.h"\n',
         "extractor frame type include")
h = once(h, '    bool ts_registered_ = false;\n',
         '    bool ts_registered_ = false;\n    bool audio_es_registered_ = false;\n    esp_extractor_frame_info_t hls_pending_frame_{};\n    bool hls_pending_frame_valid_ = false;\n',
         "extractor state")
cc.write_text(s, encoding="utf-8")
hh.write_text(h, encoding="utf-8")
print("Applied v174: audio ES registration and first-frame HLS track discovery")
