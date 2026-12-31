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

# MPEG-TS contains elementary audio streams (AAC/MP3); the HLS extractor
# needs the elementary-stream extractor registered as in Espressif's example.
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
# Release the explicitly registered parser before the registry-wide cleanup.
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
h = once(h, '    bool ts_registered_ = false;\n',
         '    bool ts_registered_ = false;\n    bool audio_es_registered_ = false;\n',
         "audio ES state")
cc.write_text(s, encoding="utf-8")
hh.write_text(h, encoding="utf-8")
print("Applied v174: registered MPEG-TS elementary audio extractor and cleanup")
