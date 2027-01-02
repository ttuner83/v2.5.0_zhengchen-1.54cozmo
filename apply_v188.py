#!/usr/bin/env python3
from pathlib import Path
import re, sys

root=Path(sys.argv[1]).resolve()
board=root/'main/boards/zhengchen/1.54tft-wifi'
radio=board/'zhengchen_web_radio.cc'
header=board/'zhengchen_web_radio.h'
drone=root/'main/features/drone_map/drone_map.cc'

# Keep Russian place matching case-insensitive and normalize ё/е consistently.
s=drone.read_text(encoding='utf-8')
old='''    return out;
}

// Reduce Russian words to a conservative stem'''
new='''    for (size_t i=0; i+1<out.size();) {
        const unsigned char c=static_cast<unsigned char>(out[i]);
        if (c==0xD1 && static_cast<unsigned char>(out[i+1])==0x91) {
            out[i]=static_cast<char>(0xD0); out[i+1]=static_cast<char>(0xB5);
            i+=2;
        } else if (c>=0xC0) i+=2;
        else ++i;
    }
    return out;
}

// Reduce Russian words to a conservative stem'''
if 'static_cast<unsigned char>(out[i+1])==0x91' not in s:
    if s.count(old)!=1: raise SystemExit('LowerUtf8 insertion point missing/ambiguous')
    s=s.replace(old,new,1)

# Do not snap arbitrary coordinates to an unrelated town when no close map anchor exists.
s=s.replace('''                if (nearest) { event_locations.insert(CanonicalName(*nearest)); contributed = true; }''',
'''                if (nearest && best <= 20 * 20) {
                    event_locations.insert(CanonicalName(*nearest));
                    contributed = true;
                }''')

# Traverse nested event payloads for coordinate objects, not just top-level arrays.
old='''            add_coordinates(item);
            const char* arrays[] = {"points", "coordinates", "locations"};
            for (const char* key : arrays) {
                cJSON* arr = cJSON_GetObjectItemCaseSensitive(item, key);
                if (cJSON_IsArray(arr)) for (cJSON* pt = arr->child; pt; pt = pt->next) add_coordinates(pt);
                else if (cJSON_IsObject(arr)) add_coordinates(arr);
            }'''
new='''            auto walk_coordinates = [&](auto&& self, const cJSON* node, int depth) -> void {
                if (!node || depth > 8) return;
                if (cJSON_IsObject(node)) {
                    add_coordinates(node);
                    for (const cJSON* child=node->child; child; child=child->next)
                        if (cJSON_IsObject(child) || cJSON_IsArray(child)) self(self,child,depth+1);
                } else if (cJSON_IsArray(node)) {
                    for (const cJSON* child=node->child; child; child=child->next)
                        if (cJSON_IsObject(child) || cJSON_IsArray(child)) self(self,child,depth+1);
                }
            };
            walk_coordinates(walk_coordinates,item,0);'''
if 'walk_coordinates(walk_coordinates,item,0)' not in s:
    if s.count(old)!=1: raise SystemExit('Argus coordinate traversal anchor missing/ambiguous')
    s=s.replace(old,new,1)
drone.write_text(s,encoding='utf-8')

# Add a continuously rotating radar beam on top of the existing 240x240 Crimea image.
s=radio.read_text(encoding='utf-8')
if '#include <cmath>' not in s:
    s=s.replace('#include <cctype>\n','#include <cctype>\n#include <cmath>\n',1)
if 'g_drone_radar_timer' not in s:
    anchor='''namespace {
std::mutex g_media_switch_mutex;'''
    block='''namespace {
std::mutex g_media_switch_mutex;
lv_obj_t* g_drone_radar_line = nullptr;
lv_timer_t* g_drone_radar_timer = nullptr;
int g_drone_radar_angle = 0;
lv_point_precise_t g_drone_radar_points[2] = {{120,120},{120,10}};
static void DroneRadarTimerCallback(lv_timer_t*) {
    if (!g_drone_radar_line) return;
    g_drone_radar_angle = (g_drone_radar_angle + 3) % 360;
    const float rad = static_cast<float>(g_drone_radar_angle) * 0.01745329252f;
    g_drone_radar_points[0] = {120,120};
    g_drone_radar_points[1] = {
        static_cast<lv_value_precise_t>(120 + std::lround(std::cos(rad)*108.0f)),
        static_cast<lv_value_precise_t>(120 + std::lround(std::sin(rad)*108.0f))
    };
    lv_line_set_points(g_drone_radar_line,g_drone_radar_points,2);
}'''
    if s.count(anchor)!=1: raise SystemExit('Radar global insertion anchor missing')
    s=s.replace(anchor,block,1)

# Replace only the map renderer, leaving radio/music/other pages untouched.
a=s.find('void ZhengchenWebRadio::ShowDroneMap(')
z=s.find('void ZhengchenWebRadio::ShowRadioUi(',a)
if a<0 or z<0: raise SystemExit('ShowDroneMap method bounds missing')
method='''void ZhengchenWebRadio::ShowDroneMap(bool show, const std::vector<ArgusMapMarker>& markers) {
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

    // Radar sweep is centered on the map and clipped by the display bounds.
    g_drone_radar_points[0]={120,120};
    g_drone_radar_points[1]={120,12};
    g_drone_radar_line=lv_line_create(root);
    lv_line_set_points(g_drone_radar_line,g_drone_radar_points,2);
    lv_obj_set_style_line_color(g_drone_radar_line,lv_color_hex(0x39FF9B),LV_PART_MAIN);
    lv_obj_set_style_line_opa(g_drone_radar_line,LV_OPA_80,LV_PART_MAIN);
    lv_obj_set_style_line_width(g_drone_radar_line,2,LV_PART_MAIN);
    lv_obj_set_style_line_rounded(g_drone_radar_line,true,LV_PART_MAIN);
    g_drone_radar_timer=lv_timer_create(DroneRadarTimerCallback,25,nullptr);

    lv_obj_t* title=lv_label_create(root);
    lv_label_set_text(title,"КАРТА КРЫМА · ARGUS");
    lv_obj_set_style_text_color(title,lv_color_hex(0xD6F4FF),LV_PART_MAIN);
    lv_obj_set_style_text_font(title,&lv_font_montserrat_14,LV_PART_MAIN);
    lv_obj_set_style_bg_color(title,lv_color_hex(0x061522),LV_PART_MAIN);
    lv_obj_set_style_bg_opa(title,LV_OPA_80,LV_PART_MAIN);
    lv_obj_set_style_pad_hor(title,4,LV_PART_MAIN);
    lv_obj_set_style_pad_ver(title,2,LV_PART_MAIN);
    lv_obj_align(title,LV_ALIGN_TOP_MID,0,2);
    for (const auto& marker:markers) {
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
    lv_obj_move_foreground(root);
}

'''
s=s[:a]+method+s[z:]
radio.write_text(s,encoding='utf-8')

# Ensure the display timer is detached on destruction as well as when the map is hidden.
s=radio.read_text(encoding='utf-8')
marker='ZhengchenWebRadio::~ZhengchenWebRadio() {'
if marker in s and 'g_drone_radar_timer' not in s[s.find(marker):s.find(marker)+500]:
    pos=s.find(marker)+len(marker)
    s=s[:pos]+'''
    if (g_drone_radar_timer) { lv_timer_del(g_drone_radar_timer); g_drone_radar_timer=nullptr; }
    g_drone_radar_line=nullptr;'''+s[pos:]
radio.write_text(s,encoding='utf-8')

# Build-time guards: IPTV stays absent, radar is live, and no bottom counter remains.
alltext='\\n'.join(p.read_text(encoding='utf-8',errors='ignore') for p in [
    header,radio,drone,root/'main/CMakeLists.txt',root/'sdkconfig.defaults.esp32s3'])
if re.search(r'zhengchen_iptv|IptvHandler|IptvPlayHandler|IptvStopHandler|self\\.iptv\\.control',alltext,re.I):
    raise SystemExit('IPTV reference unexpectedly present after v188')
if 'lv_timer_create(DroneRadarTimerCallback,25,nullptr)' not in radio.read_text(encoding='utf-8'):
    raise SystemExit('Radar timer was not installed')
if 'БПЛА %u' in radio.read_text(encoding='utf-8') or 'РАКЕТЫ %u' in radio.read_text(encoding='utf-8'):
    raise SystemExit('Old bottom map counter remains')
print('v188 map corrections applied: normalized Russian place matching, nested Argus coordinate traversal, bounded coordinate snapping, 240x240 radar sweep, removed bottom counter; IPTV remains absent.')
