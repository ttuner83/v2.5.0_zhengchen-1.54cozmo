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
# Remove orphaned IPTV JavaScript helpers left inside the embedded web page.
s=re.sub(r'(?m)^async function iptv(?:Refresh|LoadText|LoadUrl|AddChannel|DeleteChannel|Play|Stop)\\b[^\\n]*\\n','',s)
s=re.sub(r"(?m)^document\\.getElementById\\('iptvFile'\\)[^\\n]*\\n",'',s)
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
    s=s.replace(anchor,'                if (!out_pcm->empty() && !assistant_owns_output) {\n                    Esp32Music::ApplyEq(*out_pcm, codec->output_sample_rate(), codec->output_channels());\n                    app.GetAudioService().NotifyExternalOutputActivity();',1)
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
# Remove IPTV-only ESP Component Manager dependencies. These survived the source cleanup
# and caused esp_player (WHOLE_ARCHIVE), H.264, HLS and video/GMF objects to be built.
p=r/'main/idf_component.yml'; manifest=p.read_text(encoding='utf-8')
iptv_deps=('esp_player','esp_audio_render','esp_video_render','esp_video_codec','esp_extractor','esp_hls_stream','gmf_io','media_lib_sal','gmf_core','gmf_audio','gmf_video')
for dep in iptv_deps:
    manifest=re.sub(r'(?m)^  espressif/'+re.escape(dep)+r':[^\n]*\n','',manifest)
manifest='\\n'.join(line for line in manifest.split('\\n') if not re.search(r'IPTV|esp_player|gmf_audio',line,re.I))
p.write_text(manifest,encoding='utf-8')
# Keep the local MP3 component independent of the removed video player stack.
p=r/'components/esp_mp3_player/idf_component.yml'
if p.exists():
    text=p.read_text(encoding='utf-8')
    text='\\n'.join(line for line in text.split('\\n') if not re.search(r'esp_player|gmf_audio',line,re.I))
    p.write_text(text,encoding='utf-8')
# Remove the stale comment about IPTV-specific full-screen mode.
p=r/'main/display/lcd_display.h'
if p.exists():
    text=p.read_text(encoding='utf-8').replace('Exclusive full-screen mode used by IPTV/video surfaces.','Exclusive full-screen mode for media surfaces.')
    p.write_text(text,encoding='utf-8')
# The standard 16 MB partition is already selected in sdkconfig.defaults; avoid repeating it.
p=b/'config.json'
if p.exists():
    import json
    cfg=json.loads(p.read_text(encoding='utf-8'))
    for build in cfg.get('builds',[]):
        build['sdkconfig_append']=[x for x in build.get('sdkconfig_append',[]) if not x.startswith('CONFIG_PARTITION_TABLE_CUSTOM_FILENAME=')]
    p.write_text(json.dumps(cfg,ensure_ascii=False,indent=4)+'\\n',encoding='utf-8')

# Static verification.
for q in [b/'zhengchen_web_radio.h',r/'main/CMakeLists.txt',r/'sdkconfig.defaults.esp32s3',r/'scripts/build.py']:
    if re.search(r'zhengchen_iptv|IptvHandler|IptvPlayHandler|IptvStopHandler|IptvPostHandler|IsIptvActive|iptv_',q.read_text(encoding='utf-8'),re.I): raise SystemExit(f'IPTV reference remains: {q}')
print('v187 patch applied: IPTV removed; EQ feeds radio and music; centered station name; scaled live map and show/hide commands.')


# v187: serialize EQ DSP updates and persist EQ asynchronously, away from audio/UI tasks.
p=r/'main/boards/common/esp32_music.cc'; s=p.read_text(encoding='utf-8')
if '#include <mutex>' not in s: s=s.replace('#include <memory>\n','#include <memory>\n#include <mutex>\n',1)
if 'std::mutex g_eq_mutex;' not in s: s=s.replace('EqBiquad g_eq_filters[6][2];\n','EqBiquad g_eq_filters[6][2];\nstd::mutex g_eq_mutex;\n',1)
s=s.replace('for (int ch=0;ch<2;++ch) { float z1=g_eq_filters[b][ch].z1, z2=g_eq_filters[b][ch].z2; g_eq_filters[b][ch]=base; g_eq_filters[b][ch].z1=z1; g_eq_filters[b][ch].z2=z2; }',
            'for (int ch=0;ch<2;++ch) g_eq_filters[b][ch]=base;')
s=s.replace('''void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {
    LoadMusicEq();
    bool active=false; for (int i=0;i<6;++i) if (g_music_eq_db[i].load()!=0) { active=true; break; }
    if (!active || pcm.empty()) return;
    channels=channels==2?2:1; ConfigureEq(rate,channels);''',
'''void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {
    if (pcm.empty()) return;
    std::lock_guard<std::mutex> eq_lock(g_eq_mutex);
    LoadMusicEq();
    channels=channels==2?2:1;
    ConfigureEq(rate,channels);
    bool active=false; for (int i=0;i<6;++i) if (g_music_eq_db[i].load()!=0) { active=true; break; }
    if (!active) return;''')
if 'void EqSaveWorker(void*)' not in s:
    anchor='''void ApplyMusicEq(std::vector<int16_t>& pcm, int rate, int channels) {'''
    worker='''std::array<int, 6> g_eq_pending_db{};
portMUX_TYPE g_eq_save_mux = portMUX_INITIALIZER_UNLOCKED;
TaskHandle_t g_eq_save_task = nullptr;
std::atomic<bool> g_eq_save_task_started{false};
void EqSaveWorker(void*) {
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        while (ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(500)) != 0) {}
        std::array<int,6> snapshot{};
        portENTER_CRITICAL(&g_eq_save_mux);
        snapshot=g_eq_pending_db;
        portEXIT_CRITICAL(&g_eq_save_mux);
        Settings settings("radio", true);
        for (int i=0;i<6;++i) settings.SetInt("music_eq_"+std::to_string(i),snapshot[i]);
        ESP_LOGI(TAG, "EQ settings saved asynchronously");
    }
}
void ScheduleEqSave(const std::array<int,6>& values) {
    portENTER_CRITICAL(&g_eq_save_mux);
    g_eq_pending_db=values;
    portEXIT_CRITICAL(&g_eq_save_mux);
    if (!g_eq_save_task_started.exchange(true)) {
        if (xTaskCreate(EqSaveWorker,"eq_save",3072,nullptr,1,&g_eq_save_task)!=pdPASS) {
            g_eq_save_task=nullptr;
            g_eq_save_task_started.store(false);
            ESP_LOGE(TAG,"Unable to start EQ persistence worker; live EQ remains active");
            return;
        }
    }
    if (g_eq_save_task) xTaskNotifyGive(g_eq_save_task);
}

'''
    s=s.replace(anchor,worker+anchor,1)
old='''void Esp32Music::SetEqBands(const std::array<int, 6>& bands) {
    Settings settings("radio", true);
    for (int i=0;i<6;++i) { int v=std::max(-12,std::min(12,bands[i])); g_music_eq_db[i].store(v); settings.SetInt("music_eq_"+std::to_string(i),v); }
    g_music_eq_loaded.store(true);
    ESP_LOGI(TAG, "Music EQ updated: %d,%d,%d,%d,%d,%d dB", bands[0],bands[1],bands[2],bands[3],bands[4],bands[5]);
}'''
new='''void Esp32Music::SetEqBands(const std::array<int, 6>& bands) {
    std::array<int,6> applied{};
    {
        std::lock_guard<std::mutex> eq_lock(g_eq_mutex);
        for (int i=0;i<6;++i) { applied[i]=std::max(-12,std::min(12,bands[i])); g_music_eq_db[i].store(applied[i]); }
        g_music_eq_loaded.store(true);
    }
    ScheduleEqSave(applied);
    ESP_LOGI(TAG, "EQ bands replaced: %d,%d,%d,%d,%d,%d dB",
             applied[0],applied[1],applied[2],applied[3],applied[4],applied[5]);
}'''
if old not in s: raise SystemExit('v187 EQ setter anchor missing')
s=s.replace(old,new)
if 'void Esp32Music::ApplyEq(' not in s:
    s=s.replace('void Esp32Music::GetEqBands(std::array<int, 6>& bands) {',
                'void Esp32Music::ApplyEq(std::vector<int16_t>& pcm, int sample_rate, int channels) { ApplyMusicEq(pcm,sample_rate,channels); }\n\nvoid Esp32Music::GetEqBands(std::array<int, 6>& bands) {',1)
p.write_text(s,encoding='utf-8')
p=r/'main/boards/common/esp32_music.h'; s=p.read_text(encoding='utf-8')
if 'static void ApplyEq(' not in s:
    s=s.replace('    static void SetEqBands(const std::array<int, 6>& bands);\n',
                '    static void SetEqBands(const std::array<int, 6>& bands);\n    static void ApplyEq(std::vector<int16_t>& pcm, int sample_rate, int channels);\n',1)
p.write_text(s,encoding='utf-8')
p=r/'main/features/music/esp32_radio.cc'; s=p.read_text(encoding='utf-8')
anchor='''                if (!out_pcm->empty() && !assistant_owns_output) {
                    app.GetAudioService().NotifyExternalOutputActivity();'''
if 'Esp32Music::ApplyEq(*out_pcm' not in s:
    if s.count(anchor)!=1: raise SystemExit('radio output anchor missing')
    s=s.replace(anchor,'''                if (!out_pcm->empty() && !assistant_owns_output) {
                    Esp32Music::ApplyEq(*out_pcm, codec->output_sample_rate(), codec->output_channels());
                    app.GetAudioService().NotifyExternalOutputActivity();''',1)
p.write_text(s,encoding='utf-8')

# Embed the actual Taiji Pi Crimea RGB565 map, resampled to the Zhengchen 240x240 panel.
import base64, zlib, struct
map_raw=zlib.decompress(base64.b64decode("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"))
if len(map_raw)!=240*240*2: raise SystemExit('Invalid embedded Crimea map payload')
vals=struct.unpack('<'+'H'*(240*240),map_raw)
map_path=b/'crimea_map_image_240.h'
with map_path.open('w',encoding='utf-8') as f:
    f.write('#pragma once\n#include <lvgl.h>\n\n// Taiji Pi Crimea map, resampled from 360x360 to Zhengchen 240x240.\n')
    f.write('static const uint16_t kCrimeaMapPixels240[240 * 240] = {\n')
    for i in range(0,len(vals),12): f.write('    '+', '.join(f'0x{x:04X}' for x in vals[i:i+12])+',\n')
    f.write('};\nstatic const lv_image_dsc_t kCrimeaMapImage240 = {\n')
    f.write('    .header = { .magic = LV_IMAGE_HEADER_MAGIC, .cf = LV_COLOR_FORMAT_RGB565, .flags = 0, .w = 240, .h = 240, .stride = 480, .reserved_2 = 0 },\n')
    f.write('    .data_size = sizeof(kCrimeaMapPixels240),\n    .data = reinterpret_cast<const uint8_t*>(kCrimeaMapPixels240),\n};\n')

# Use the actual image as the background; scale the original 360px Argus anchors by 2/3.
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
if '#include "crimea_map_image_240.h"' not in s:
    s=s.replace('#include "zhengchen_web_radio.h"\n','#include "zhengchen_web_radio.h"\n#include "crimea_map_image_240.h"\n',1)
a=s.find('void ZhengchenWebRadio::ShowDroneMap(')
z=s.find('void ZhengchenWebRadio::ShowRadioUi(',a)
if a<0 or z<0: raise SystemExit('ShowDroneMap method bounds not found')
method='''void ZhengchenWebRadio::ShowDroneMap(bool show, const std::vector<ArgusMapMarker>& markers) {
    auto display=Board::GetInstance().GetDisplay();
    if (!display) return;
    DisplayLockGuard lock(display);
    if (!lock) return;
    if (!show) {
        if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
        return;
    }
    if (drone_map_root_) { lv_obj_del(drone_map_root_); drone_map_root_=nullptr; }
    lv_obj_t* root=lv_obj_create(lv_screen_active());
    drone_map_root_=root;
    lv_obj_set_size(root,240,240); lv_obj_set_pos(root,0,0);
    lv_obj_set_style_bg_color(root,lv_color_hex(0x020A0B),LV_PART_MAIN);
    lv_obj_set_style_bg_opa(root,LV_OPA_COVER,LV_PART_MAIN);
    lv_obj_set_style_border_width(root,0,LV_PART_MAIN);
    lv_obj_set_style_pad_all(root,0,LV_PART_MAIN);
    lv_obj_clear_flag(root,LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t* map=lv_image_create(root);
    lv_image_set_src(map,&kCrimeaMapImage240);
    lv_obj_set_pos(map,0,0);
    lv_obj_clear_flag(map,LV_OBJ_FLAG_CLICKABLE);
    lv_obj_t* title=lv_label_create(root);
    lv_label_set_text(title,"КАРТА КРЫМА · ARGUS");
    lv_obj_set_style_text_color(title,lv_color_hex(0xD6F4FF),LV_PART_MAIN);
    lv_obj_set_style_text_font(title,&lv_font_montserrat_14,LV_PART_MAIN);
    lv_obj_set_style_bg_color(title,lv_color_hex(0x061522),LV_PART_MAIN);
    lv_obj_set_style_bg_opa(title,LV_OPA_80,LV_PART_MAIN);
    lv_obj_set_style_pad_hor(title,4,LV_PART_MAIN);
    lv_obj_set_style_pad_ver(title,2,LV_PART_MAIN);
    lv_obj_align(title,LV_ALIGN_TOP_MID,0,2);
    unsigned uav=0, missile=0;
    for (const auto& marker:markers) {
        if (marker.missile) ++missile; else ++uav;
        const int x=std::clamp(marker.x*2/3,5,234);
        const int y=std::clamp(marker.y*2/3,5,234);
        lv_obj_t* pulse=lv_obj_create(root);
        lv_obj_set_size(pulse,17,17); lv_obj_set_pos(pulse,x-8,y-8);
        lv_obj_set_style_radius(pulse,LV_RADIUS_CIRCLE,LV_PART_MAIN);
        lv_obj_set_style_bg_opa(pulse,LV_OPA_TRANSP,LV_PART_MAIN);
        lv_obj_set_style_border_color(pulse,marker.missile?lv_color_hex(0xFFB34D):lv_color_hex(0xFF3B55),LV_PART_MAIN);
        lv_obj_set_style_border_width(pulse,2,LV_PART_MAIN);
        lv_obj_t* dot=lv_obj_create(root);
        lv_obj_set_size(dot,8,8); lv_obj_set_pos(dot,x-4,y-4);
        lv_obj_set_style_radius(dot,LV_RADIUS_CIRCLE,LV_PART_MAIN);
        lv_obj_set_style_bg_color(dot,marker.missile?lv_color_hex(0xFFB34D):lv_color_hex(0xFF304A),LV_PART_MAIN);
        lv_obj_set_style_bg_opa(dot,LV_OPA_COVER,LV_PART_MAIN);
        lv_obj_set_style_border_color(dot,lv_color_hex(0xFFFFFF),LV_PART_MAIN);
        lv_obj_set_style_border_width(dot,1,LV_PART_MAIN);
        lv_obj_t* label=lv_label_create(root);
        lv_label_set_text(label,marker.name.c_str());
        lv_obj_set_width(label,66);
        lv_label_set_long_mode(label,LV_LABEL_LONG_DOT);
        lv_obj_set_style_text_color(label,lv_color_hex(0xFFFFFF),LV_PART_MAIN);
        lv_obj_set_style_text_font(label,&lv_font_montserrat_14,LV_PART_MAIN);
        lv_obj_set_style_bg_color(label,lv_color_hex(0x061522),LV_PART_MAIN);
        lv_obj_set_style_bg_opa(label,LV_OPA_70,LV_PART_MAIN);
        lv_obj_set_style_pad_hor(label,2,LV_PART_MAIN);
        lv_obj_set_pos(label,x<120?std::min(170,x+8):std::max(2,x-72),std::clamp(y-8,20,222));
    }
    lv_obj_t* legend=lv_label_create(root);
    char summary[56];
    snprintf(summary,sizeof(summary),"БПЛА %u   РАКЕТЫ %u",uav,missile);
    lv_label_set_text(legend,summary);
    lv_obj_set_style_text_color(legend,lv_color_hex(0xFFFFFF),LV_PART_MAIN);
    lv_obj_set_style_text_font(legend,&lv_font_montserrat_14,LV_PART_MAIN);
    lv_obj_set_style_bg_color(legend,lv_color_hex(0x061522),LV_PART_MAIN);
    lv_obj_set_style_bg_opa(legend,LV_OPA_80,LV_PART_MAIN);
    lv_obj_set_style_pad_hor(legend,4,LV_PART_MAIN);
    lv_obj_align(legend,LV_ALIGN_BOTTOM_MID,0,-2);
    lv_obj_move_foreground(root);
}

'''
s=s[:a]+method+s[z:]
p.write_text(s,encoding='utf-8')

# Explicit short-click window: the previous zero value could leave single-click events disabled.
p=b/'zhengchen-1.54tft-wifi.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('volume_up_button_(VOLUME_UP_BUTTON_GPIO, false, 700),','volume_up_button_(VOLUME_UP_BUTTON_GPIO, false, 700, 250),')
s=s.replace('volume_down_button_(VOLUME_DOWN_BUTTON_GPIO, false, 700) {','volume_down_button_(VOLUME_DOWN_BUTTON_GPIO, false, 700, 250) {')
s=s.replace('''        volume_up_button_.OnClick([this]() {
            power_save_timer_->WakeUp();''','''        volume_up_button_.OnClick([this]() {
            ESP_LOGI(TAG, "GPIO %d short click: volume up", (int)VOLUME_UP_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
s=s.replace('''        volume_up_button_.OnLongPress([this]() {
            power_save_timer_->WakeUp();''','''        volume_up_button_.OnLongPress([this]() {
            ESP_LOGI(TAG, "GPIO %d long press: next station/song", (int)VOLUME_UP_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
s=s.replace('''        volume_down_button_.OnClick([this]() {
            power_save_timer_->WakeUp();''','''        volume_down_button_.OnClick([this]() {
            ESP_LOGI(TAG, "GPIO %d short click: volume down", (int)VOLUME_DOWN_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
s=s.replace('''        volume_down_button_.OnLongPress([this]() {
            power_save_timer_->WakeUp();''','''        volume_down_button_.OnLongPress([this]() {
            ESP_LOGI(TAG, "GPIO %d long press: previous station/song", (int)VOLUME_DOWN_BUTTON_GPIO);
            power_save_timer_->WakeUp();''')
p.write_text(s,encoding='utf-8')

# Keep network/audio switching off the button/UI task and give workers enough stack.
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('xTaskCreate(&ZhengchenWebRadio::StationSwitchTask, "radio_switch", 4096, this, 5, nullptr)',
            'xTaskCreate(&ZhengchenWebRadio::StationSwitchTask, "radio_switch", 8192, this, 5, nullptr)')
s=s.replace('xTaskCreate(&ZhengchenWebRadio::MusicSwitchTask, "music_switch", 6144, this, 5, nullptr)',
            'xTaskCreate(&ZhengchenWebRadio::MusicSwitchTask, "music_switch", 8192, this, 5, nullptr)')
s=s.replace('xTaskCreate(&ZhengchenWebRadio::MusicSwitchTask, "music_switch", 6144, self, 5, nullptr)',
            'xTaskCreate(&ZhengchenWebRadio::MusicSwitchTask, "music_switch", 8192, self, 5, nullptr)')
s=s.replace('''            ESP_LOGE(TAG, "Could not create station-switch task; switching synchronously as fallback");
            const int requested = pending_station_slot_.exchange(-1);
            if (requested >= 0) StartRadioNow(requested);''',
'''            ESP_LOGE(TAG, "Could not create station-switch worker; request retained without blocking the caller");''')
p.write_text(s,encoding='utf-8')

# Keep the source routing observable; short=volume and long=previous/next.
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('''    if (music_active || music_ui_visible_) {
        if (long_press) {''','''    if (music_active || music_ui_visible_) {
        ESP_LOGI(TAG, "Physical key routed to music: %s / %s", up ? "UP" : "DOWN", long_press ? "long-track" : "short-volume");
        if (long_press) {''')
s=s.replace('''    if (radio_active || radio_ui_visible_) {
        if (long_press) {''','''    if (radio_active || radio_ui_visible_) {
        ESP_LOGI(TAG, "Physical key routed to radio: %s / %s", up ? "UP" : "DOWN", long_press ? "long-station" : "short-volume");
        if (long_press) {''')
p.write_text(s,encoding='utf-8')

# Keep source routing observable; short press changes volume, long press changes station/song.
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
s=s.replace('''    if (music_active || music_ui_visible_) {
        if (long_press) {''','''    if (music_active || music_ui_visible_) {
        ESP_LOGI(TAG, "Physical key routed to music: %s / %s", up ? "UP" : "DOWN", long_press ? "long-track" : "short-volume");
        if (long_press) {''')
s=s.replace('''    if (radio_active || radio_ui_visible_) {
        if (long_press) {''','''    if (radio_active || radio_ui_visible_) {
        ESP_LOGI(TAG, "Physical key routed to radio: %s / %s", up ? "UP" : "DOWN", long_press ? "long-station" : "short-volume");
        if (long_press) {''')
p.write_text(s,encoding='utf-8')

# Serialize cross-source handoffs so radio and music workers cannot stop/start each other concurrently.
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')
if '#include <mutex>' not in s:
    s=s.replace('#include <atomic>\n','#include <atomic>\n#include <mutex>\n',1)
if 'std::mutex g_media_switch_mutex;' not in s:
    s=s.replace('namespace {\nstruct ApiHttpBuffer', 'namespace {\nstd::mutex g_media_switch_mutex;\nstruct ApiHttpBuffer',1)
for signature in [
    'void ZhengchenWebRadio::StartRadioNow(int slot) {',
    'bool ZhengchenWebRadio::PlayMusicSearch(const std::string& song, const std::string& artist, bool add_history, uint32_t playlist_generation) {',
    'bool ZhengchenWebRadio::ConfirmShortSongPlayback() {'
]:
    if signature not in s: raise SystemExit('Missing media switch function: '+signature)
    s=s.replace(signature,signature+'\n    std::lock_guard<std::mutex> media_switch_lock(g_media_switch_mutex);',1)
p.write_text(s,encoding='utf-8')

# Verification: no fake coastline renderer and EQ persistence must not run in the request callback.
if 'kCrimeaMapImage240' not in (b/'zhengchen_web_radio.cc').read_text(encoding='utf-8'): raise SystemExit('Real Crimea image is not connected')
if 'ScheduleEqSave(applied)' not in (r/'main/boards/common/esp32_music.cc').read_text(encoding='utf-8'): raise SystemExit('Async EQ persistence missing')
if 'ApplyEq(*out_pcm' not in (r/'main/features/music/esp32_radio.cc').read_text(encoding='utf-8'): raise SystemExit('Radio EQ path missing')
print('v187 patch applied: real 240x240 Crimea map; deterministic EQ with async persistence; button timing and async switch workers.')
