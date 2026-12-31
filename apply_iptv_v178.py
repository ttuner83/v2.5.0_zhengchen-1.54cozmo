#!/usr/bin/env python3
"""Route IPTV playback through the existing owned HLS extractor/reader path."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
source = root / "main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
text = source.read_text(encoding="utf-8")
pattern = re.compile(r"bool ZhengchenIptv::PlayChannel\(int index\) \{.*?\n\}\n\nbool ZhengchenIptv::PlayFirst\(\)", re.S)
match = pattern.search(text)
if not match:
    raise SystemExit("Could not locate PlayChannel() block; refusing unsafe patch")

replacement = r'''bool ZhengchenIptv::PlayChannel(int index) {
    std::lock_guard<std::mutex> lock(player_mutex_);
    ESP_LOGI(TAG, "PlayChannel requested: index=%d channels=%u", index, static_cast<unsigned>(channels_.size()));
    if (index < 0 || index >= static_cast<int>(channels_.size())) {
        ESP_LOGE(TAG, "IPTV channel index out of range: %d", index);
        return false;
    }
    if (!EnsurePlayer()) {
        ESP_LOGE(TAG, "PlayChannel aborted: EnsurePlayer failed");
        return false;
    }
    if (!StopHlsReaderAndWait(15000)) {
        ESP_LOGE(TAG, "PlayChannel aborted: previous HLS reader did not stop");
        return false;
    }

    esp_player_state_t state = ESP_PLAYER_STATE_IDLE;
    if (esp_player_get_state(player_, &state) == ESP_PLAYER_ERR_OK &&
        state != ESP_PLAYER_STATE_IDLE && state != ESP_PLAYER_STATE_STOPPED &&
        state != ESP_PLAYER_STATE_FINISHED && state != ESP_PLAYER_STATE_ERROR) {
        if (!StopPlayerAndWait(6000)) {
            ESP_LOGE(TAG, "Refusing to switch IPTV channel: previous player session did not stop cleanly");
            return false;
        }
    }

    auto& board = Board::GetInstance();
    if (auto display = board.GetDisplay()) display->SetPowerSaveMode(false);
    if (auto backlight = board.GetBacklight()) backlight->RestoreBrightness();
    board.SetPowerSaveLevel(PowerSaveLevel::PERFORMANCE);
    const esp_err_t wifi_ps_err = esp_wifi_set_ps(WIFI_PS_NONE);
    if (wifi_ps_err != ESP_OK) {
        ESP_LOGW(TAG, "Could not disable Wi-Fi power save for IPTV: %s", esp_err_to_name(wifi_ps_err));
    }
    Application::GetInstance().GetAudioService().SetExternalOutputActive(true);
    if (audio_codec_ && !audio_codec_->output_enabled()) audio_codec_->EnableOutput(true);

    ESP_LOGI(TAG, "Starting IPTV through owned HLS extractor/reader (no native ESP_PLAYER HLS IO)");
    if (!StartHlsChannel(index)) {
        ESP_LOGE(TAG, "Owned HLS reader failed to start for channel %d", index);
        active_.store(false);
        Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
        ZhengchenWebRadio::UpdateWifiPowerSave();
        SetUi(true, "Ошибка запуска HLS");
        return false;
    }
    ZhengchenWebRadio::UpdateWifiPowerSave();
    return true;
}

bool ZhengchenIptv::PlayFirst()'''
text = text[:match.start()] + replacement + text[match.end():]
if "Starting IPTV through owned HLS extractor/reader" not in text:
    raise SystemExit("Patch verification failed: new HLS route marker missing")
play = text[text.index("bool ZhengchenIptv::PlayChannel(int index)") : text.index("bool ZhengchenIptv::PlayFirst()")]
if "StartHlsChannel(index)" not in play or 'esp_player_set_url(player_, url.c_str())' in play:
    raise SystemExit("Patch verification failed: PlayChannel still uses native URL playback")
source.write_text(text, encoding="utf-8")
print("Patched PlayChannel to invoke StartHlsChannel(index); native HLS URL path removed.")
