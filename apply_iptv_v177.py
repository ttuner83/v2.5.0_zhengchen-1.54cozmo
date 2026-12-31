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

once('#include "board.h"\n', '#include "board.h"\n#include "application.h"\n#include "zhengchen_web_radio.h"\n#include "esp_wifi.h"\n', "include application, radio and Wi-Fi APIs")
once('''        buffer_cfg.extractor_pool_size = 512 * 1024;
        buffer_cfg.audio_render_frame_ms = 40;
        buffer_cfg.http_read_buf_size = 128 * 1024;
        buffer_cfg.prebuffer_resume_ms = 1500;
        buffer_cfg.rebuffer_enter_ms = 500;
        buffer_cfg.rebuffer_resume_ms = 1800;
        buffer_cfg.rebuffer_grace_ms = 1200;''', '''        buffer_cfg.extractor_pool_size = 1024 * 1024;
        buffer_cfg.audio_render_frame_ms = 40;
        buffer_cfg.http_read_buf_size = 512 * 1024;
        buffer_cfg.prebuffer_resume_ms = 2500;
        buffer_cfg.rebuffer_enter_ms = 1000;
        buffer_cfg.rebuffer_resume_ms = 3000;
        buffer_cfg.rebuffer_grace_ms = 2500;''', "increase HLS read-ahead and rebuffer budget")
once('''            case ESP_PLAYER_EVENT_STOPPED:
            case ESP_PLAYER_EVENT_FINISHED:
                self->active_.store(false);
                break;
            case ESP_PLAYER_EVENT_ERROR:
                self->active_.store(false);
                self->SetUi(true, "Ошибка потока");
                break;''', '''            case ESP_PLAYER_EVENT_STOPPED:
            case ESP_PLAYER_EVENT_FINISHED:
                self->active_.store(false);
                Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
                ZhengchenWebRadio::UpdateWifiPowerSave();
                break;
            case ESP_PLAYER_EVENT_ERROR:
                // Keep the IPTV page awake so the user can retry/switch channels.
                self->active_.store(true);
                Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
                ZhengchenWebRadio::UpdateWifiPowerSave();
                self->SetUi(true, "Ошибка потока");
                break;''', "retain IPTV error UI and release audio power")
once('''    if (audio_codec_ && !audio_codec_->output_enabled()) audio_codec_->EnableOutput(true);
    const std::string url = channels_[index].url;''', '''    auto& board = Board::GetInstance();
    if (auto display = board.GetDisplay()) display->SetPowerSaveMode(false);
    if (auto backlight = board.GetBacklight()) backlight->RestoreBrightness();
    board.SetPowerSaveLevel(PowerSaveLevel::PERFORMANCE);
    const esp_err_t wifi_ps_err = esp_wifi_set_ps(WIFI_PS_NONE);
    if (wifi_ps_err != ESP_OK) ESP_LOGW(TAG, "Could not disable Wi-Fi power save for IPTV: %s", esp_err_to_name(wifi_ps_err));
    Application::GetInstance().GetAudioService().SetExternalOutputActive(true);
    if (audio_codec_ && !audio_codec_->output_enabled()) audio_codec_->EnableOutput(true);
    const std::string url = channels_[index].url;''', "hold Wi-Fi, LCD and audio output awake during IPTV")
once('''        display_->SetExclusiveOverlayMode(false);
        active_.store(false);
        return false;
    }
    active_.store(true);
    SetUi(true, "Подключение к каналу…");''', '''        display_->SetExclusiveOverlayMode(false);
        active_.store(false);
        Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
        ZhengchenWebRadio::UpdateWifiPowerSave();
        return false;
    }
    active_.store(true);
    ZhengchenWebRadio::UpdateWifiPowerSave();
    SetUi(true, "Подключение к каналу…");''', "release power state on synchronous player start failure")
once('''    active_.store(false);
    if (audio_codec_ && !audio_output_was_enabled_ && audio_codec_->output_enabled())
        audio_codec_->EnableOutput(false);
    SetUi(false);
    if (display_) display_->SetExclusiveOverlayMode(false);
    return had_session;''', '''    active_.store(false);
    Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
    ZhengchenWebRadio::UpdateWifiPowerSave();
    if (audio_codec_ && !audio_output_was_enabled_ && audio_codec_->output_enabled())
        audio_codec_->EnableOutput(false);
    SetUi(false);
    if (display_) display_->SetExclusiveOverlayMode(false);
    return had_session;''', "release audio and Wi-Fi power hold on IPTV stop")

cc.write_text(s, encoding="utf-8")
print("Applied IPTV v177: keep Wi-Fi/LCD/audio awake, larger HLS buffers, retain error UI")
