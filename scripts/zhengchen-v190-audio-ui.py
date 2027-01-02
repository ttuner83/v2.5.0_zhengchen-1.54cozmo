from pathlib import Path
import sys

root = Path(sys.argv[1])

def replace(path, old, new, count=1):
    p = root / path
    s = p.read_text()
    n = s.count(old)
    if n < count:
        raise SystemExit(f"{path}: expected at least {count} occurrences, got {n}")
    p.write_text(s.replace(old, new, count))

# Six-band EQ: process all cascaded filters in float, then use one look-ahead
# limiter with fast attack and gradual release. Never clip after each band.
p = root / "main/boards/common/esp32_music.cc"
s = p.read_text()
old = """void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {
    if (pcm.empty()) return;
    std::lock_guard<std::mutex> eq_lock(g_eq_mutex);
    LoadMusicEq();
    channels=channels==2?2:1;
    ConfigureEq(rate,channels);
    bool active=false; for (int i=0;i<6;++i) if (g_music_eq_db[i].load()!=0) { active=true; break; }
    if (!active) return;
    for (size_t i=0;i<pcm.size();++i) {
        const int ch=static_cast<int>(i%channels);
        float x=static_cast<float>(pcm[i]);
        for (int b=0;b<6;++b) { auto& q=g_eq_filters[b][ch]; const float y=q.b0*x+q.z1; q.z1=q.b1*x-q.a1*y+q.z2; q.z2=q.b2*x-q.a2*y; x=y; }
        x=std::max(-32768.0f,std::min(32767.0f,x)); pcm[i]=static_cast<int16_t>(x);
    }
}"""
new = """float g_eq_limiter_gain[2] = {1.0f, 1.0f};
void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {
    if (pcm.empty()) return;
    std::lock_guard<std::mutex> eq_lock(g_eq_mutex);
    LoadMusicEq();
    channels=channels==2?2:1;
    ConfigureEq(rate,channels);
    bool active=false; for (int i=0;i<6;++i) if (g_music_eq_db[i].load()!=0) { active=true; break; }
    if (!active) return;

    // Keep the complete cascade in float. Clipping after each band creates
    // harsh distortion and destroys headroom before later bands are applied.
    std::vector<float> filtered(pcm.size());
    float peak[2] = {0.0f, 0.0f};
    for (size_t i=0;i<pcm.size();++i) {
        const int ch=static_cast<int>(i%channels);
        float x=static_cast<float>(pcm[i]);
        for (int b=0;b<6;++b) { auto& q=g_eq_filters[b][ch]; const float y=q.b0*x+q.z1; q.z1=q.b1*x-q.a1*y+q.z2; q.z2=q.b2*x-q.a2*y; x=y; }
        filtered[i]=x;
        peak[ch]=std::max(peak[ch],std::fabs(x));
    }
    constexpr float ceiling=30000.0f;
    float target[2] = {1.0f,1.0f};
    for (int ch=0;ch<channels;++ch) if (peak[ch]>ceiling) target[ch]=ceiling/peak[ch];
    for (size_t i=0;i<pcm.size();++i) {
        const int ch=static_cast<int>(i%channels);
        if (target[ch]<g_eq_limiter_gain[ch]) g_eq_limiter_gain[ch]=target[ch];
        else g_eq_limiter_gain[ch]+= (1.0f-g_eq_limiter_gain[ch])*0.00025f;
        const float x=filtered[i]*g_eq_limiter_gain[ch];
        pcm[i]=static_cast<int16_t>(std::max(-32760.0f,std::min(32760.0f,x)));
    }
}"""
if s.count(old) != 1:
    raise SystemExit("EQ function mismatch")
p.write_text(s.replace(old, new))

# Keep independent player level at 0..100; the protected master stage adds +6 dB.
replace("main/boards/common/esp32_music.cc",
        "value = std::max(0, std::min(200, value));",
        "value = std::max(0, std::min(100, value));")
replace("main/boards/common/esp32_music.cc",
        "volume = std::max(0, std::min(200, volume));",
        "volume = std::max(0, std::min(100, volume));")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "Esp32Music::SetVolume(std::max(0, std::min(200, mv->valueint)));",
        "Esp32Music::SetVolume(std::max(0, std::min(100, mv->valueint)));")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        'id="musicVolume" type="number" min="0" max="200" value="100"',
        'id="musicVolume" type="number" min="0" max="100" value="100"')
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "6-полосный эквалайзер радио и музыкального плеера",
        "6-полосный эквалайзер музыкального плеера")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "Настройка применяется к радио и музыке, не меняет звук помощника.",
        "Настройка применяется к музыкальному плееру, не меняет звук радио и помощника.")

# Add headers needed by the limiter implementations and LCD overlay API.
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        '#include "display/display.h"\\n',
        '#include "display/display.h"\\n#include "display/lcd_display.h"\\n')
replace("main/audio/codecs/no_audio_codec.cc",
        "#include <esp_log.h>\n",
        "#include <esp_log.h>\n#include <algorithm>\n")
replace("main/features/music/esp32_radio.cc",
        "#include <esp_heap_caps.h>\n",
        "#include <esp_heap_caps.h>\n#include <cmath>\n")

# Shared assistant/player output: 2x 32-bit I2S gain with block look-ahead limiter.
p = root / "main/audio/codecs/no_audio_codec.cc"
s = p.read_text()
old = """    // output_volume_: 0-100
    // volume_factor_: 0-65536
    int32_t volume_factor = pow(double(output_volume_) / 100.0, 2) * 65536;
    for (int i = 0; i < samples; i++) {
        int64_t temp = int64_t(data[i]) * volume_factor; // 使用 int64_t 进行乘法运算
        if (temp > INT32_MAX) {
            buffer[i] = INT32_MAX;
        } else if (temp < INT32_MIN) {
            buffer[i] = INT32_MIN;
        } else {
            buffer[i] = static_cast<int32_t>(temp);
        }
    }"""
new = """    // Preserve the existing 0..100 volume curve, then add +6 dB in the
    // 32-bit I2S domain. The limiter only catches peaks above DAC headroom.
    const double volume_factor = std::pow(static_cast<double>(output_volume_) / 100.0, 2.0) * 65536.0 * 2.0;
    double peak = 0.0;
    for (int i=0;i<samples;++i) peak=std::max(peak,std::fabs(static_cast<double>(data[i])*volume_factor));
    constexpr double ceiling=static_cast<double>(INT32_MAX)*0.92;
    const float target_gain = peak>ceiling ? static_cast<float>(ceiling/peak) : 1.0f;
    static float limiter_gain=1.0f; // Write() is serialized by data_if_mutex_.
    for (int i=0;i<samples;++i) {
        if (target_gain<limiter_gain) limiter_gain=target_gain;
        else limiter_gain+=(1.0f-limiter_gain)*0.00025f;
        double scaled=static_cast<double>(data[i])*volume_factor*limiter_gain;
        if (scaled>INT32_MAX) scaled=INT32_MAX;
        else if (scaled<INT32_MIN) scaled=INT32_MIN;
        buffer[i]=static_cast<int32_t>(scaled);
    }"""
if s.count(old) != 1:
    raise SystemExit("NoAudioCodec Write block mismatch")
p.write_text(s.replace(old, new))

# Radio: retain its 2x gain in a separate PCM path, dynamically limit before
# 16-bit conversion, bypass assistant master gain, and never apply music EQ.
p = root / "main/features/music/esp32_radio.cc"
s = p.read_text()
old = """                auto output_codec = Board::GetInstance().GetAudioCodec();
                const int assistant_volume = output_codec ? output_codec->output_volume() : 70;
                // Compensate the shared hardware codec level so the assistant volume
                // slider does not also change perceived radio loudness (except mute).
                const float assistant_compensation = assistant_volume > 0
                    ? (70.0f / static_cast<float>(assistant_volume)) : 1.0f;
                const float radio_gain = (static_cast<float>(radio_volume) / 100.0f) * GetRadioBaseGain() * assistant_compensation * duck_gain;

                std::vector<int16_t> amplified_buffer(final_sample_count);
                for (int i = 0; i < final_sample_count; ++i) {
                    float sample = static_cast<float>(final_pcm_data[i]) * radio_gain;

                    if (sample > static_cast<float>(INT16_MAX)) {
                        sample = static_cast<float>(INT16_MAX);
                    } else if (sample < static_cast<float>(INT16_MIN)) {
                        sample = static_cast<float>(INT16_MIN);
                    }
                    amplified_buffer[i] = static_cast<int16_t>(sample);
                }"""
new = """                const float radio_gain = (static_cast<float>(radio_volume) / 100.0f) * GetRadioBaseGain() * duck_gain;

                std::vector<float> radio_float(final_sample_count);
                float radio_peak=0.0f;
                for (int i=0;i<final_sample_count;++i) {
                    radio_float[i]=static_cast<float>(final_pcm_data[i])*radio_gain;
                    radio_peak=std::max(radio_peak,std::fabs(radio_float[i]));
                }
                // Block look-ahead limiting avoids the old hard 16-bit clipping.
                constexpr float radio_ceiling=30000.0f;
                const float radio_target=radio_peak>radio_ceiling?radio_ceiling/radio_peak:1.0f;
                static float radio_limiter_gain=1.0f;
                std::vector<int16_t> amplified_buffer(final_sample_count);
                for (int i=0;i<final_sample_count;++i) {
                    if (radio_target<radio_limiter_gain) radio_limiter_gain=radio_target;
                    else radio_limiter_gain+=(1.0f-radio_limiter_gain)*0.00025f;
                    const float sample=radio_float[i]*radio_limiter_gain;
                    amplified_buffer[i]=static_cast<int16_t>(std::max(-30000.0f,std::min(30000.0f,sample)));
                }"""
if s.count(old) != 1:
    raise SystemExit("Radio gain block mismatch")
s = s.replace(old, new)
if "assistant_compensation" in s:
    raise SystemExit("radio compensation block remains")
old = "                    Esp32Music::ApplyEq(*out_pcm, codec->output_sample_rate(), codec->output_channels());\n"
if s.count(old) != 1:
    raise SystemExit("radio EQ call mismatch")
s = s.replace(old, "")
old = "                    codec->OutputData(*out_pcm);"
if s.count(old) != 1:
    raise SystemExit("radio output call mismatch")
s = s.replace(old, "                    codec->OutputDataRaw(*out_pcm);")
p.write_text(s)

# Keep the established 2x radio pre-gain; the new PCM limiter now protects it.
p = root / "main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc"
s = p.read_text()
old = """void ZhengchenWebRadio::ShowDroneMap(bool show, const std::vector<ArgusMapMarker>& markers) {
    auto display=Board::GetInstance().GetDisplay();
    if (!display) return;
    DisplayLockGuard lock(display);
    if (!lock) return;
    if (!show) {
        if (g_drone_radar_timer) { lv_timer_del(g_drone_radar_timer); g_drone_radar_timer=nullptr; }
        g_drone_radar_line=nullptr;
        if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
        return;
    }
    if (g_drone_radar_timer) { lv_timer_del(g_drone_radar_timer); g_drone_radar_timer=nullptr; }
    g_drone_radar_line=nullptr;
    if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
    lv_obj_t* root=lv_obj_create(lv_screen_active());"""
new = """void ZhengchenWebRadio::ShowDroneMap(bool show, const std::vector<ArgusMapMarker>& markers) {
    auto display=Board::GetInstance().GetDisplay();
    if (!display) return;
    if (show) {
        if (radio_ui_visible_) ShowRadioUi(false);
        if (music_ui_visible_) ShowMusicUi(false);
        if (auto lcd=display->GetLcdDisplay()) lcd->SetExclusiveOverlayMode(true);
    }
    {
    DisplayLockGuard lock(display);
    if (!lock) return;
    if (!show) {
        if (g_drone_radar_timer) { lv_timer_del(g_drone_radar_timer); g_drone_radar_timer=nullptr; }
        g_drone_radar_line=nullptr;
        if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
    } else {
    if (g_drone_radar_timer) { lv_timer_del(g_drone_radar_timer); g_drone_radar_timer=nullptr; }
    g_drone_radar_line=nullptr;
    if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
    lv_obj_t* root=lv_obj_create(lv_screen_active());"""
if s.count(old) != 1:
    raise SystemExit("ShowDroneMap opening mismatch")
s = s.replace(old, new)
old = """    lv_obj_move_foreground(root);
}

void ZhengchenWebRadio::ShowRadioUi(bool show) {
    if (show && music_ui_visible_) ShowMusicUi(false);"""
new = """    lv_obj_move_foreground(root);
    }
    }
    if (!show && !radio_ui_visible_ && !music_ui_visible_) {
        if (auto lcd=display->GetLcdDisplay()) lcd->SetExclusiveOverlayMode(false);
    }
}

void ZhengchenWebRadio::ShowRadioUi(bool show) {
    if (show && music_ui_visible_) ShowMusicUi(false);
    if (show && drone_map_root_) ShowDroneMap(false);"""
if s.count(old) != 1:
    raise SystemExit("ShowDroneMap close mismatch")
s = s.replace(old, new)
# Separate the percentage and station title vertically: the previous 3.0x
# percentage transform overlapped the station panel and obscured its text.
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "lv_obj_set_pos(radio_volume_label_, 84, 100);",
        "lv_obj_set_pos(radio_volume_label_, 84, 82);")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "lv_obj_set_style_transform_scale(radio_volume_label_, 300, LV_PART_MAIN);",
        "lv_obj_set_style_transform_scale(radio_volume_label_, 200, LV_PART_MAIN);")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "lv_obj_set_size(title_panel, 184, 36);",
        "lv_obj_set_size(title_panel, 184, 38);")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "lv_obj_set_pos(title_panel, 28, 116);",
        "lv_obj_set_pos(title_panel, 28, 120);")
replace("main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc",
        "lv_obj_set_style_transform_scale(radio_station_label_, 320, LV_PART_MAIN);",
        "lv_obj_set_style_transform_scale(radio_station_label_, 220, LV_PART_MAIN);")

# Explicitly bring the station name above its panel and volume overlay.
s = s.replace("""    lv_obj_move_foreground(title_panel);
    lv_obj_move_foreground(radio_volume_label_);""",
              """    lv_obj_move_foreground(title_panel);
    lv_obj_move_foreground(radio_station_label_);
    lv_obj_move_foreground(radio_volume_label_);""")
s = s.replace("""            lv_obj_move_foreground(radio_ui_root_);
            radio_ui_visible_ = true;""",
              """            lv_obj_move_foreground(radio_ui_root_);
            if (radio_station_label_) lv_obj_move_foreground(radio_station_label_);
            if (radio_volume_label_) lv_obj_move_foreground(radio_volume_label_);
            radio_ui_visible_ = true;""")
# Acquire/release exclusive full-screen ownership with each custom page.
s = s.replace("""    display->SetRadioLowMotionMode(show);
}""",
              """    display->SetRadioLowMotionMode(show);
    if (auto lcd=display->GetLcdDisplay()) lcd->SetExclusiveOverlayMode(show || music_ui_visible_ || drone_map_root_ != nullptr);
}""", 1)
s = s.replace("""void ZhengchenWebRadio::ShowMusicUi(bool show) {
    EnsureMusicUi();""",
              """void ZhengchenWebRadio::ShowMusicUi(bool show) {
    if (show && radio_ui_visible_) ShowRadioUi(false);
    if (show && drone_map_root_) ShowDroneMap(false);
    EnsureMusicUi();""")
s = s.replace("""    display->SetRadioLowMotionMode(show);
}

void ZhengchenWebRadio::UpdateMusicUi()""",
              """    display->SetRadioLowMotionMode(show);
    if (auto lcd=display->GetLcdDisplay()) lcd->SetExclusiveOverlayMode(show || radio_ui_visible_ || drone_map_root_ != nullptr);
}

void ZhengchenWebRadio::UpdateMusicUi()""", 1)
p.write_text(s)

print("v190 audio, EQ and exclusive-screen changes applied")
