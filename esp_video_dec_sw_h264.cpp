/*
 * Zhengchen ESP32-S3 H.264 decoder backend.
 * Keep Espressif tinyH264 for Baseline streams; fall back to OpenH264 for
 * Main/High/Extended SPS profiles that tinyH264 cannot decode.
 */
#include "esp_video_dec_h264.h"
#include "esp_video_dec_reg.h"
#include "video_codec_utils.h"
#include "esp_h264_dec.h"
#include "esp_h264_dec_sw.h"
#include "codec_api.h"
#include "codec_app_def.h"
#include "esp_log.h"
#include <algorithm>
#include <cstring>
#include <vector>

#define TAG "SW_H264_HYBRID"
#define TYPICAL_DECODE_WIDTH   368
#define TYPICAL_DECODE_HEIGHT  288
#define TYPICAL_DECODE_FPS     7
#define MAX_DECODE_WIDTH       640
#define MAX_DECODE_HEIGHT      480

struct sw_h264_t {
    esp_h264_dec_handle_t tiny_handle = nullptr;
    esp_h264_dec_param_sw_handle_t tiny_param = nullptr;
    esp_h264_dec_out_frame_t tiny_out{};

    ISVCDecoder* openh264 = nullptr;
    SBufferInfo open_info{};
    unsigned char* open_planes[3] = {};
    bool open_active = false;
    bool open_params_seeded = false;
    bool open_pending = false;
    uint8_t profile_idc = 0;
    std::vector<uint8_t> cached_sps;
    std::vector<uint8_t> cached_pps;
    bool open_pending_idr = false;
    uint32_t open_pending_pts = 0;
    uint32_t open_pending_dts = 0;

    uint32_t width = 0;
    uint32_t height = 0;
    uint8_t* last_dec_data = nullptr;
    uint32_t last_consume_size = 0;
    bool tiny_pending = false;
    bool tiny_pending_idr = false;
    std::vector<uint8_t> scratch;
};

static esp_video_codec_pixel_fmt_t sw_h264_outputs[] = {
    ESP_VIDEO_CODEC_PIXEL_FMT_YUV420P,
};

static esp_vc_err_t sw_h264_dec_get_caps(esp_video_dec_caps_t* caps)
{
    caps->in_frame_align = 1;
    caps->out_frame_align = 1;
    caps->out_fmts = sw_h264_outputs;
    caps->out_fmt_num = ELEMENTS_OF(sw_h264_outputs);
    caps->typical_res.width = TYPICAL_DECODE_WIDTH;
    caps->typical_res.height = TYPICAL_DECODE_HEIGHT;
    caps->typical_fps = TYPICAL_DECODE_FPS;
    caps->max_res.width = MAX_DECODE_WIDTH;
    caps->max_res.height = MAX_DECODE_HEIGHT;
    return ESP_VC_ERR_OK;
}

static size_t find_start_code(const uint8_t* data, size_t size, size_t from, size_t* code_len)
{
    for (size_t i = from; i + 3 <= size; ++i) {
        if (data[i] == 0 && data[i + 1] == 0) {
            if (data[i + 2] == 1) { *code_len = 3; return i; }
            if (i + 4 <= size && data[i + 2] == 0 && data[i + 3] == 1) { *code_len = 4; return i; }
        }
    }
    return size;
}

static bool valid_nal_header(uint8_t h)
{
    const uint8_t type = h & 0x1f;
    return !(h & 0x80) && type >= 1 && type <= 23;
}

static uint8_t detect_sps_profile(const uint8_t* data, size_t size)
{
    size_t sc_len = 0;
    size_t sc = find_start_code(data, size, 0, &sc_len);
    if (sc < size) {
        while (sc < size) {
            size_t next_len = 0;
            const size_t nal = sc + sc_len;
            const size_t next = find_start_code(data, size, nal, &next_len);
            const size_t end = next < size ? next : size;
            if (nal + 1 < end && (data[nal] & 0x1f) == 7) return data[nal + 1];
            if (next >= size) break;
            sc = next;
            sc_len = next_len;
        }
    } else if (size > 1 && valid_nal_header(data[0]) && (data[0] & 0x1f) == 7) {
        return data[1];
    }
    return 0;
}

static void cache_h264_params(sw_h264_t* dec, const uint8_t* data, size_t size)
{
    size_t sc_len = 0;
    size_t sc = find_start_code(data, size, 0, &sc_len);
    while (sc < size) {
        const size_t nal = sc + sc_len;
        size_t next_len = 0;
        const size_t next = find_start_code(data, size, nal, &next_len);
        const size_t end = next < size ? next : size;
        if (nal < end && valid_nal_header(data[nal])) {
            const uint8_t type = data[nal] & 0x1f;
            if (type == 7 && end - sc <= 1024) {
                dec->cached_sps.assign(data + sc, data + end);
                if (nal + 1 < end) dec->profile_idc = data[nal + 1];
            } else if (type == 8 && end - sc <= 1024) {
                dec->cached_pps.assign(data + sc, data + end);
            }
        }
        if (next >= size) break;
        sc = next;
        sc_len = next_len;
    }
}

static bool prepare_annexb(sw_h264_t* dec, const uint8_t* data, size_t size,
                           const uint8_t** out_data, size_t* out_size)
{
    if (!data || !size || size > 256 * 1024) return false;
    size_t sc_len = 0;
    const size_t sc = find_start_code(data, size, 0, &sc_len);
    if (sc < size) {
        *out_data = data + sc;
        *out_size = size - sc;
        return true;
    }
    // Normalize a single raw NAL or common four-byte AVCC length-prefixed NALs.
    static const uint8_t prefix[] = {0, 0, 0, 1};
    dec->scratch.clear();
    if (size > 5) {
        size_t pos = 0;
        bool avcc = true;
        dec->scratch.reserve(size + 16);
        while (pos + 4 < size) {
            const uint32_t n = (static_cast<uint32_t>(data[pos]) << 24) |
                               (static_cast<uint32_t>(data[pos + 1]) << 16) |
                               (static_cast<uint32_t>(data[pos + 2]) << 8) |
                               static_cast<uint32_t>(data[pos + 3]);
            pos += 4;
            if (!n || n > size - pos || !valid_nal_header(data[pos])) { avcc = false; break; }
            dec->scratch.insert(dec->scratch.end(), prefix, prefix + sizeof(prefix));
            dec->scratch.insert(dec->scratch.end(), data + pos, data + pos + n);
            pos += n;
        }
        if (avcc && pos == size && !dec->scratch.empty()) {
            *out_data = dec->scratch.data();
            *out_size = dec->scratch.size();
            return true;
        }
        dec->scratch.clear();
    }
    if (!valid_nal_header(data[0])) return false;
    dec->scratch.insert(dec->scratch.end(), prefix, prefix + sizeof(prefix));
    dec->scratch.insert(dec->scratch.end(), data, data + size);
    *out_data = dec->scratch.data();
    *out_size = dec->scratch.size();
    return true;
}

static bool open_openh264(sw_h264_t* dec)
{
    if (dec->openh264) return true;
    if (WelsCreateDecoder(&dec->openh264) != 0 || !dec->openh264) {
        ESP_LOGE(TAG, "OpenH264 decoder allocation failed");
        dec->openh264 = nullptr;
        return false;
    }
    SDecodingParam param{};
    param.uiTargetDqLayer = static_cast<unsigned char>(-1);
    param.eEcActiveIdc = ERROR_CON_SLICE_MV_COPY_CROSS_IDR_FREEZE_RES_CHANGE;
    param.sVideoProperty.size = sizeof(param.sVideoProperty);
    param.sVideoProperty.eVideoBsType = VIDEO_BITSTREAM_AVC;
    if (dec->openh264->Initialize(&param) != 0) {
        ESP_LOGE(TAG, "OpenH264 Initialize failed");
        WelsDestroyDecoder(dec->openh264);
        dec->openh264 = nullptr;
