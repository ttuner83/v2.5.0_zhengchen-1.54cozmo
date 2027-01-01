#!/usr/bin/env python3
from pathlib import Path
import re, sys
r=Path(sys.argv[1]).resolve(); b=r/'main/boards/zhengchen/1.54tft-wifi'
def sub(p,pat,repl,flags=re.S):
    x=p.read_text(encoding='utf-8'); y=re.sub(pat,repl,x,flags=flags); p.write_text(y,encoding='utf-8')
# Remove IPTV API, routes, UI and build dependencies.
p=b/'zhengchen_web_radio.h'; s=p.read_text(encoding='utf-8')
for x in ['#include "zhengchen_iptv.h"\n','    bool IsIptvActive() const { return iptv_.IsActive(); }\n','    ZhengchenIptv iptv_;\n']:
    s=s.replace(x,'')
s=re.sub(r'    static esp_err_t Iptv(?:Play|Stop)?Handler\(httpd_req_t\* req\);\n','',s)
s=re.sub(r'    esp_err_t HandleIptv(?:Play|Stop)?\(httpd_req_t\* req\);\n','',s); p.write_text(s,encoding='utf-8')
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('#include "zhengchen_iptv.h"\n','').replace(' || iptv_.IsActive()','').replace('    iptv_.Stop();\n','')
s=re.sub(r'    if \(radio->iptv_\.IsActive\(\)\) \{.*?\n    \}\n','',s)
s=re.sub(r'    mcp\.AddTool\("self\.iptv\.control",.*?\n        \}\);\n\n','',s)
s=re.sub(r'    httpd_uri_t iptv(?:_post|_play|_stop)? = .*?;\n','',s)
s=re.sub(r'    httpd_register_uri_handler\(server_, &iptv(?:_post|_play|_stop)?\);\n','',s)
s=re.sub(r'esp_err_t ZhengchenWebRadio::IptvHandler\(httpd_req_t\* req\).*?(?=esp_err_t ZhengchenWebRadio::HandleConfigGet\()', '',s)
s=re.sub(r'    if \(iptv_\.IsActive\(\)\) \{.*?\n    \}\n','',s)
s=re.sub(r'<button class="tab" data-tab="iptv".*?</button>','',s)
s=re.sub(r'<section id="tab-iptv".*?</section>\n','',s)
s=re.sub(r'async function iptvRefresh\(\).*?document\.getElementById\(\'iptvFile\'\)\.addEventListener\(.*?\);\n','',s)
s=s.replace('load();loadConfig();loadEq();iptvRefresh();','load();loadConfig();loadEq();')
s=s.replace('6-полосный эквалайзер музыкального плеера','6-полосный эквалайзер радио и музыкального плеера').replace('Настройка применяется к музыке, не меняет звук помощника и интернет-радио.','Настройка применяется к радио и музыке, не меняет звук помощника.')
s=s.replace('lv_obj_set_size(title_panel, 136, 28);\n    lv_obj_set_pos(title_panel, 52, 117);','lv_obj_set_size(title_panel, 184, 34);\n    lv_obj_set_pos(title_panel, 28, 103);')
s=s.replace('lv_obj_set_width(radio_station_label_, 200);\n    lv_obj_set_height(radio_station_label_, 36);','lv_obj_set_width(radio_station_label_, 178);\n    lv_obj_set_height(radio_station_label_, 30);')
s=s.replace('    if (music_ui_visible_) ShowMusicUi(false);\n    if (server_) {','    if (music_ui_visible_) ShowMusicUi(false);\n    ShowDroneMap(false);\n    if (server_) {')
p.write_text(s,encoding='utf-8')
p=r/'main/CMakeLists.txt'; s=p.read_text(encoding='utf-8')
a=s.find("# CMake's dependency expansion runs before Kconfig board symbols are reliable.")
if a>=0:
    z=s.find('endif()\n',a)
    if z<0: raise SystemExit('CMake IPTV block terminator missing')
    s=s[:a]+s[z+len('endif()\n\n'):]
s=s.replace('                        ${ZHENGCHEN_IPTV_REQUIRES}\n','').replace('                        ${ZHENGCHEN_IPTV_PRIV_REQUIRES}\n',''); p.write_text(s,encoding='utf-8')
p=b/'config.json'; s=p.read_text(encoding='utf-8').replace('partitions/v2/16m_zhengchen_iptv.csv','partitions/v2/16m.csv'); p.write_text(s,encoding='utf-8')
p=r/'sdkconfig.defaults.esp32s3'; s=p.read_text(encoding='utf-8')
s=re.sub(r'(?m)^# Zhengchen IPTV:.*\n(?:CONFIG_ESP_PLAYER_ENABLE_AUDIO=y\nCONFIG_ESP_PLAYER_ENABLE_VIDEO=y\nCONFIG_ESP_PLAYER_ENABLE_HTTP_IO=y\nCONFIG_ESP_PLAYER_ENABLE_HLS_IO=y\nCONFIG_ESP_VIDEO_RENDER_LVGL_BACKEND_SUPPORT=y\n)?(?:\n# IPTV v179:.*\nCONFIG_TS_EXTRACTOR_SUPPORT=y\n)?','',s); p.write_text(s,encoding='utf-8')
for q in [b/'zhengchen_iptv.cc',b/'zhengchen_iptv.h',r/'partitions/v2/16m_zhengchen_iptv.csv']:
    if q.exists(): q.unlink()
# Remove build.py hooks that existed only for IPTV.
p=r/'scripts/build.py'; s=p.read_text(encoding='utf-8')
s=re.sub(r'def _patch_zhengchen_iptv_video_renderer\(\) -> None:.*?(?=def _configure_build\()', '',s,flags=re.S)
s=re.sub(r'def _patch_zhengchen_iptv_h264_decoder\(\) -> None:.*?(?=def _configure_build\()', '',s,flags=re.S)
s=s.replace('    _patch_zhengchen_iptv_video_renderer()\n    _patch_zhengchen_iptv_h264_decoder()\n    _run_idf("reconfigure", preview=preview)\n',''); p.write_text(s,encoding='utf-8')
# Share the six-band biquad DSP with the radio's decoded PCM output.
p=r/'main/boards/common/esp32_music.h'; s=p.read_text(encoding='utf-8')
if 'static void ApplyEq(' not in s: s=s.replace('    static void SetEqBands(const std::array<int, 6>& bands);\n','    static void SetEqBands(const std::array<int, 6>& bands);\n    static void ApplyEq(std::vector<int16_t>& pcm, int sample_rate, int channels);\n',1)
p.write_text(s,encoding='utf-8')
p=r/'main/boards/common/esp32_music.cc'; s=p.read_text(encoding='utf-8')
if 'void Esp32Music::ApplyEq(' not in s: s=s.replace('void Esp32Music::GetEqBands(std::array<int, 6>& bands) {','void Esp32Music::ApplyEq(std::vector<int16_t>& pcm, int sample_rate, int channels) { ApplyMusicEq(pcm, sample_rate, channels); }\n\nvoid Esp32Music::GetEqBands(std::array<int, 6>& bands) {',1)
p.write_text(s,encoding='utf-8')
p=r/'main/features/music/esp32_radio.cc'; s=p.read_text(encoding='utf-8')
anchor='                if (!out_pcm->empty() && !assistant_owns_output) {\n                    app.GetAudioService().NotifyExternalOutputActivity();'
if 'Esp32Music::ApplyEq(*out_pcm' not in s:
    if s.count(anchor)!=1: raise SystemExit('radio PCM output anchor missing')
    s=s.replace(anchor,'                if (!out_pcm->empty() && !assistant_owns_output) {\n                    Esp32Music::ApplyEq(*out_pcm, codec->output_sample_rate(), 1);\n                    app.GetAudioService().NotifyExternalOutputActivity();',1)
p.write_text(s,encoding='utf-8')
# Add a live 240x240 map overlay; original Argus point coordinates are scaled with the coastline.
p=r/'main/features/drone_map/drone_map.h'; s=p.read_text(encoding='utf-8')
if 'struct ArgusMapMarker' not in s:
    p.write_text('#pragma once\n#include <string>\n#include <vector>\nstruct ArgusMapMarker { std::string name; int x=0; int y=0; bool missile=false; };\nstd::string RefreshArgusMapMarkers(std::vector<ArgusMapMarker>& markers);\nclass ArgusVoiceQuery { public: ArgusVoiceQuery(); ~ArgusVoiceQuery(); private: void RegisterTool(); };\n',encoding='utf-8')
p=r/'main/features/drone_map/drone_map.cc'; s=p.read_text(encoding='utf-8')
if '#include <mutex>' not in s: s=s.replace('#include <vector>\n','#include <vector>\n#include <mutex>\n',1)
if 'g_map_markers_mutex' not in s: s=s.replace('constexpr size_t kMaxResponseBytes = 512 * 1024;\n','constexpr size_t kMaxResponseBytes = 512 * 1024;\nstd::mutex g_map_markers_mutex;\nstd::vector<ArgusMapMarker> g_map_markers;\n',1)
if 'g_map_markers.clear();' not in s: s=s.replace('std::string QueryArgusLocations() {\n    ResponseBuffer r;','std::string QueryArgusLocations() {\n    { std::lock_guard<std::mutex> lock(g_map_markers_mutex); g_map_markers.clear(); }\n    ResponseBuffer r;',1)
if 'std::vector<ArgusMapMarker> map_markers;' not in s:
    anchor='    const size_t total_locations = uav_locations.size() + missile_locations.size();\n'
    add='''    std::vector<ArgusMapMarker> map_markers;
    auto add_group = [&](const std::set<std::string>& names, bool missile) {
        for (const auto& name : names) for (const auto& point : kMapPoints)
            if (CanonicalName(point) == name) { map_markers.push_back({name,point.x,point.y,missile}); break; }
    };
    add_group(uav_locations,false); add_group(missile_locations,true);
    { std::lock_guard<std::mutex> lock(g_map_markers_mutex); g_map_markers=map_markers; }
    const size_t total_locations = uav_locations.size() + missile_locations.size();
'''
    if s.count(anchor)!=1: raise SystemExit('Argus map snapshot anchor missing')
    s=s.replace(anchor,add,1)
if 'std::string RefreshArgusMapMarkers(' not in s:
    anchor='} // namespace\n\n// <<ttuner83>> ArgusMap voice-query and drone/alert information integration.\n'
    add='''} // namespace
std::string RefreshArgusMapMarkers(std::vector<ArgusMapMarker>& markers) {
    const std::string status=QueryArgusLocations();
    std::lock_guard<std::mutex> lock(g_map_markers_mutex); markers=g_map_markers; return status;
}

// <<ttuner83>> ArgusMap voice-query and drone/alert information integration.
'''
    if s.count(anchor)!=1: raise SystemExit('Argus public wrapper anchor missing')
    s=s.replace(anchor,add,1)
p.write_text(s,encoding='utf-8')
p=b/'zhengchen_web_radio.h'; s=p.read_text(encoding='utf-8')
if 'features/drone_map/drone_map.h' not in s: s=s.replace('#include "features/music/esp32_radio.h"\n','#include "features/music/esp32_radio.h"\n#include "features/drone_map/drone_map.h"\n',1)
if 'ShowDroneMap(' not in s: s=s.replace('    void SetPageIndicator(int page);\n','    void SetPageIndicator(int page);\n    void ShowDroneMap(bool show, const std::vector<ArgusMapMarker>& markers = {});\n',1)
if 'drone_map_root_' not in s: s=s.replace('    bool radio_ui_visible_ = false;\n','    bool radio_ui_visible_ = false;\n    lv_obj_t* drone_map_root_ = nullptr;\n',1)
p.write_text(s,encoding='utf-8')
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
if 'self.drone_map.display' not in s:
    anchor='''        });
}

ZhengchenWebRadio::~ZhengchenWebRadio() {'''
    tool='''        });
    mcp.AddTool("self.drone_map.display",
        "Показать или скрыть графическую карту дронов на экране устройства. action=show — обновить метки Argus и показать; action=hide — закрыть. Вызывай для команд включить/показать и выключить/скрыть карту дронов.",
        PropertyList({Property("action", kPropertyTypeString, "show")}),
        [this](const PropertyList& p) -> ReturnValue {
            const std::string action=p["action"].value<std::string>();
            if (action=="hide" || action=="off" || action=="close") { ShowDroneMap(false); return std::string("Карта дронов выключена."); }
            if (action!="show" && action!="on") return std::string("Укажи show или hide.");
            std::vector<ArgusMapMarker> markers;
            const std::string status=RefreshArgusMapMarkers(markers);
            ShowDroneMap(true,markers); return status;
        });
}

ZhengchenWebRadio::~ZhengchenWebRadio() {'''
    if s.count(anchor)!=1: raise SystemExit('drone MCP insertion anchor missing')
    s=s.replace(anchor,tool,1)
if 'void ZhengchenWebRadio::ShowDroneMap(' not in s:
    anchor='void ZhengchenWebRadio::ShowRadioUi(bool show) {'
    method='''void ZhengchenWebRadio::ShowDroneMap(bool show, const std::vector<ArgusMapMarker>& markers) {
    if (show) { ShowRadioUi(false); ShowMusicUi(false); }
    auto display=Board::GetInstance().GetDisplay(); if (!display) return;
    DisplayLockGuard lock(display); if (!lock) return;
    if (!show) { if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; } return; }
    if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
    lv_obj_t* root=lv_obj_create(lv_screen_active()); drone_map_root_=root;
    lv_obj_set_size(root,240,240); lv_obj_set_pos(root,0,0);
    lv_obj_set_style_bg_color(root,lv_color_hex(0x030B14),LV_PART_MAIN);
    lv_obj_set_style_bg_opa(root,LV_OPA_COVER,LV_PART_MAIN);
    lv_obj_set_style_border_width(root,0,LV_PART_MAIN); lv_obj_set_style_pad_all(root,0,LV_PART_MAIN);
    lv_obj_clear_flag(root,LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t* title=lv_label_create(root); lv_label_set_text(title,"КАРТА ДРОНОВ · ARGUS");
    lv_obj_set_style_text_color(title,lv_color_hex(0x69D8FF),LV_PART_MAIN);
    lv_obj_set_style_text_font(title,&lv_font_montserrat_14,LV_PART_MAIN); lv_obj_align(title,LV_ALIGN_TOP_MID,0,3);
    static const lv_point_precise_t shape[]={{45,82},{62,65},{82,58},{103,62},{121,76},{143,79},{161,91},{180,91},{199,100},{220,103},{240,115},{260,126},{280,137},{298,151},{311,169},{306,184},{292,194},{279,204},{268,222},{255,240},{244,259},{230,276},{214,291},{197,302},{180,305},{163,298},{149,286},{136,270},{122,251},{109,232},{95,216},{82,198},{68,180},{56,160},{47,140},{41,120},{42,101},{45,82}};
    static lv_point_precise_t scaled[sizeof(shape)/sizeof(shape[0])];
    for(size_t i=0;i<sizeof(shape)/sizeof(shape[0]);++i){scaled[i].x=shape[i].x*2/3;scaled[i].y=shape[i].y*2/3+10;}
    lv_obj_t* coast=lv_line_create(root); lv_line_set_points(coast,scaled,sizeof(scaled)/sizeof(scaled[0]));
    lv_obj_set_style_line_color(coast,lv_color_hex(0x267B9A),LV_PART_MAIN);
    lv_obj_set_style_line_width(coast,2,LV_PART_MAIN); lv_obj_set_style_line_rounded(coast,true,LV_PART_MAIN);
    unsigned uav=0,missile=0;
    for(const auto& m:markers){
        if(m.missile)++missile;else ++uav;
        const int x=std::clamp(m.x*2/3,3,230), y=std::clamp(m.y*2/3+10,23,224);
        lv_obj_t* dot=lv_obj_create(root); lv_obj_set_size(dot,m.missile?9:7,m.missile?9:7);
        lv_obj_set_pos(dot,x-3,y-3); lv_obj_set_style_radius(dot,LV_RADIUS_CIRCLE,LV_PART_MAIN);
        lv_obj_set_style_bg_color(dot,m.missile?lv_color_hex(0xFFB34D):lv_color_hex(0xFF4058),LV_PART_MAIN);
        lv_obj_set_style_bg_opa(dot,LV_OPA_COVER,LV_PART_MAIN);
        lv_obj_set_style_border_color(dot,lv_color_hex(0xFFFFFF),LV_PART_MAIN); lv_obj_set_style_border_width(dot,1,LV_PART_MAIN);
        lv_obj_t* label=lv_label_create(root); lv_label_set_text(label,m.name.c_str()); lv_obj_set_width(label,72);
        lv_label_set_long_mode(label,LV_LABEL_LONG_DOT); lv_obj_set_style_text_color(label,lv_color_hex(0xD7E9F4),LV_PART_MAIN);
        lv_obj_set_style_text_font(label,&lv_font_montserrat_14,LV_PART_MAIN); lv_obj_set_pos(label,std::clamp(x+4,2,166),std::clamp(y-7,20,222));
    }
    lv_obj_t* legend=lv_label_create(root); char summary[64]; snprintf(summary,sizeof(summary),"БПЛА: %u   РАКЕТЫ: %u",uav,missile);
    lv_label_set_text(legend,summary); lv_obj_set_style_text_color(legend,lv_color_hex(0xB5D7E8),LV_PART_MAIN);
    lv_obj_set_style_text_font(legend,&lv_font_montserrat_14,LV_PART_MAIN); lv_obj_align(legend,LV_ALIGN_BOTTOM_MID,0,-3);
}

'''
    if s.count(anchor)!=1: raise SystemExit('drone render insertion anchor missing')
    s=s.replace(anchor,method+anchor,1)
p.write_text(s,encoding='utf-8')

# v187: make EQ state deterministic across every apply/reset and serialize DSP access.
p=r/'main/boards/common/esp32_music.cc'; s=p.read_text(encoding='utf-8')
if '#include <mutex>' not in s: s=s.replace('#include <memory>\\n','#include <memory>\\n#include <mutex>\\n',1)
if 'std::mutex g_eq_mutex;' not in s: s=s.replace('EqBiquad g_eq_filters[6][2];\\n','EqBiquad g_eq_filters[6][2];\\nstd::mutex g_eq_mutex;\\n',1)
s=s.replace('void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {\\n    LoadMusicEq();',
'''void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {
    std::lock_guard<std::mutex> eq_lock(g_eq_mutex);
    LoadMusicEq();''')
s=s.replace('for (int ch=0;ch<2;++ch) { float z1=g_eq_filters[b][ch].z1, z2=g_eq_filters[b][ch].z2; g_eq_filters[b][ch]=base; g_eq_filters[b][ch].z1=z1; g_eq_filters[b][ch].z2=z2; }',
'''for (int ch=0;ch<2;++ch) { g_eq_filters[b][ch]=base; }''')
old='''void Esp32Music::SetEqBands(const std::array<int, 6>& bands) {
    Settings settings("radio", true);
    for (int i=0;i<6;++i) { int v=std::max(-12,std::min(12,bands[i])); g_music_eq_db[i].store(v); settings.SetInt("music_eq_"+std::to_string(i),v); }
    g_music_eq_loaded.store(true);
    ESP_LOGI(TAG, "Music EQ updated: %d,%d,%d,%d,%d,%d dB", bands[0],bands[1],bands[2],bands[3],bands[4],bands[5]);
}'''
new='''void Esp32Music::SetEqBands(const std::array<int, 6>& bands) {
    std::array<int, 6> applied{};
    {
        std::lock_guard<std::mutex> eq_lock(g_eq_mutex);
        for (int i=0;i<6;++i) {
            applied[i]=std::max(-12,std::min(12,bands[i]));
            g_music_eq_db[i].store(applied[i]);
            g_eq_cached_db[i]=999; // force coefficient rebuild and clear all delay state
            for (int ch=0;ch<2;++ch) g_eq_filters[i][ch]=EqBiquad{};
        }
        g_eq_cached_rate=0;
        g_eq_cached_channels=0;
        g_music_eq_loaded.store(true);
    }
    // Persist only after the live DSP state has been atomically replaced.
    Settings settings("radio", true);
    for (int i=0;i<6;++i) settings.SetInt("music_eq_"+std::to_string(i),applied[i]);
    ESP_LOGI(TAG, "Music EQ replaced (not stacked): %d,%d,%d,%d,%d,%d dB",
             applied[0],applied[1],applied[2],applied[3],applied[4],applied[5]);
}'''
if old not in s: raise SystemExit('v187 EQ setter anchor missing')
s=s.replace(old,new)
p.write_text(s,encoding='utf-8')
# v187: correct the public contract and add explicit physical-button event diagnostics.
p=b/'zhengchen_web_radio.h'; s=p.read_text(encoding='utf-8')
s=s.replace('Physical buttons on boards without a touchscreen: short=track/station, long=volume.',
            'Physical buttons: short=volume, long=previous/next station or track.')
p.write_text(s,encoding='utf-8')
p=b/'zhengchen-1.54tft-wifi.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('''        volume_up_button_.OnClick([this]() {
            power_save_timer_->WakeUp();''','''        volume_up_button_.OnClick([this]() {
            ESP_LOGI(TAG, "Physical button GPIO %d: short press (volume up)", (int)VOLUME_UP_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
s=s.replace('''        volume_up_button_.OnLongPress([this]() {
            power_save_timer_->WakeUp();''','''        volume_up_button_.OnLongPress([this]() {
            ESP_LOGI(TAG, "Physical button GPIO %d: long press (next)", (int)VOLUME_UP_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
s=s.replace('''        volume_down_button_.OnClick([this]() {
            power_save_timer_->WakeUp();''','''        volume_down_button_.OnClick([this]() {
            ESP_LOGI(TAG, "Physical button GPIO %d: short press (volume down)", (int)VOLUME_DOWN_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
s=s.replace('''        volume_down_button_.OnLongPress([this]() {
            power_save_timer_->WakeUp();''','''        volume_down_button_.OnLongPress([this]() {
            ESP_LOGI(TAG, "Physical button GPIO %d: long press (previous)", (int)VOLUME_DOWN_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
p.write_text(s,encoding='utf-8')
# Make button handling independent of transient decoder state while its player UI is active.
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('''    if (music_active || music_ui_visible_) {
        if (long_press) {''','''    if (music_active || music_ui_visible_) {
        ESP_LOGI(TAG, "Physical key routed to music: %s, %s",
                 up ? "UP" : "DOWN", long_press ? "long/track" : "short/volume");
        if (long_press) {''')
s=s.replace('''    if (radio_active || radio_ui_visible_) {
        if (long_press) {''','''    if (radio_active || radio_ui_visible_) {
        ESP_LOGI(TAG, "Physical key routed to radio: %s, %s",
                 up ? "UP" : "DOWN", long_press ? "long/station" : "short/volume");
        if (long_press) {''')
p.write_text(s,encoding='utf-8')

# Static verification.
for q in [b/'zhengchen_web_radio.cc',b/'zhengchen_web_radio.h',r/'main/CMakeLists.txt',r/'sdkconfig.defaults.esp32s3',r/'scripts/build.py']:
    if re.search(r'iptv|Iptv',q.read_text(encoding='utf-8'),re.I): raise SystemExit(f'IPTV reference remains: {q}')
print('v187 patch applied: IPTV removed; EQ feeds radio and music; centered station name; scaled live map and show/hide commands.')
