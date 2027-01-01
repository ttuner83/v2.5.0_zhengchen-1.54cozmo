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
#include <new>

#define TAG "SW_H264_HYBRID"
#define TYPICAL_DECODE_WIDTH   368
#define TYPICAL_DECODE_HEIGHT  288
#define TYPICAL_DECODE_FPS     7
#define TYPICAL_FPS_REFER_FREQ 240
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
    std::vector<uint8_t> decode_input;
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
    caps->typical_fps = video_codec_calc_typical_fps(TYPICAL_DECODE_FPS, TYPICAL_FPS_REFER_FREQ);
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
        return false;
    }
    dec->open_active = true;
    ESP_LOGW(TAG, "Using OpenH264 fallback for Main/High profile stream");
    if (dec->tiny_handle) {
        esp_h264_dec_close(dec->tiny_handle);
        esp_h264_dec_del(dec->tiny_handle);
        dec->tiny_handle = nullptr;
        dec->tiny_param = nullptr;
    }
    return true;
}

static esp_vc_err_t copy_open_output(sw_h264_t* dec, esp_video_dec_out_frame_t* out)
{
    const int w = dec->open_info.UsrData.sSystemBuffer.iWidth;
    const int h = dec->open_info.UsrData.sSystemBuffer.iHeight;
    const int y_stride = dec->open_info.UsrData.sSystemBuffer.iStride[0];
    const int uv_stride = dec->open_info.UsrData.sSystemBuffer.iStride[1];
    if (w <= 0 || h <= 0 || (w & 1) || (h & 1) || !dec->open_planes[0] ||
        !dec->open_planes[1] || !dec->open_planes[2] || y_stride < w || uv_stride < w / 2) {
        ESP_LOGE(TAG, "OpenH264 returned invalid I420 frame %dx%d strides=%d/%d", w, h, y_stride, uv_stride);
        return ESP_VC_ERR_FAIL;
    }
    const uint32_t y_size = static_cast<uint32_t>(w) * h;
    const uint32_t c_size = static_cast<uint32_t>(w / 2) * (h / 2);
    const uint32_t needed = y_size + c_size * 2;
    if (!out->data || out->size < needed) return ESP_VC_ERR_BUF_NOT_ENOUGH;
    uint8_t* dst = out->data;
    for (int y = 0; y < h; ++y)
        memcpy(dst + static_cast<size_t>(y) * w,
               dec->open_planes[0] + static_cast<size_t>(y) * y_stride, w);
    uint8_t* u_dst = dst + y_size;
    uint8_t* v_dst = u_dst + c_size;
    for (int y = 0; y < h / 2; ++y) {
        memcpy(u_dst + static_cast<size_t>(y) * (w / 2),
               dec->open_planes[1] + static_cast<size_t>(y) * uv_stride, w / 2);
        memcpy(v_dst + static_cast<size_t>(y) * (w / 2),
               dec->open_planes[2] + static_cast<size_t>(y) * uv_stride, w / 2);
    }
    dec->width = static_cast<uint32_t>(w);
    dec->height = static_cast<uint32_t>(h);
    out->pts = dec->open_pending_pts;
    out->dts = dec->open_pending_dts;
    out->decoded_size = needed;
    out->frame_type = dec->open_pending_idr ? ESP_VIDEO_CODEC_FRAME_TYPE_IDR : ESP_VIDEO_CODEC_FRAME_TYPE_P;
    dec->open_pending = false;
    dec->last_dec_data = nullptr;
    return ESP_VC_ERR_OK;
}

static esp_vc_err_t decode_openh264(sw_h264_t* dec, esp_video_dec_in_frame_t* in,
                                    esp_video_dec_out_frame_t* out)
{
    if (dec->open_pending && dec->last_dec_data == in->data) {
        esp_vc_err_t ret = copy_open_output(dec, out);
        if (ret == ESP_VC_ERR_OK) in->consumed = dec->last_consume_size;
        return ret;
    }
    if (!in->data || !in->size) {
        in->consumed = 0;
        out->decoded_size = 0;
        return ESP_VC_ERR_NO_MORE_DATA;
    }

    const uint8_t* data = nullptr;
    size_t size = 0;
    if (!prepare_annexb(dec, in->data, in->size, &data, &size)) {
        ESP_LOGW(TAG, "OpenH264 skipped malformed H.264 input (%lu bytes)", static_cast<unsigned long>(in->size));
        in->consumed = in->size;
        out->decoded_size = 0;
        return ESP_VC_ERR_OK;
    }

    cache_h264_params(dec, data, size);
    bool has_sps = false;
    bool has_pps = false;
    bool idr = false;
    size_t sc_len = 0;
    size_t sc = find_start_code(data, size, 0, &sc_len);
    while (sc < size) {
        const size_t nal_start = sc + sc_len;
        size_t next_len = 0;
        const size_t next = find_start_code(data, size, nal_start, &next_len);
        const size_t nal_end = next < size ? next : size;
        if (nal_start < nal_end && valid_nal_header(data[nal_start])) {
            const uint8_t type = data[nal_start] & 0x1f;
            has_sps = has_sps || type == 7;
            has_pps = has_pps || type == 8;
            idr = idr || type == 5;
        }
        if (next >= size) break;
        sc = next;
        sc_len = next_len;
    }

    // OpenH264 expects a complete Annex-B access unit. If a live join starts
    // directly at an IDR, prepend parameter sets cached from earlier TS packets.
    dec->decode_input.clear();
    if (idr && !has_sps && !dec->cached_sps.empty())
        dec->decode_input.insert(dec->decode_input.end(), dec->cached_sps.begin(), dec->cached_sps.end());
    if (idr && !has_pps && !dec->cached_pps.empty())
        dec->decode_input.insert(dec->decode_input.end(), dec->cached_pps.begin(), dec->cached_pps.end());
    dec->decode_input.insert(dec->decode_input.end(), data, data + size);
    const uint8_t* decode_data = dec->decode_input.data();
    const size_t decode_size = dec->decode_input.size();
    if (decode_size == 0 || decode_size > 256 * 1024) {
        in->consumed = in->size;
        out->decoded_size = 0;
        ESP_LOGW(TAG, "OpenH264 rejected oversized access unit: %lu", static_cast<unsigned long>(decode_size));
        return ESP_VC_ERR_OK;
    }

    // Submit the whole access unit in one call. Feeding individual NALs and
    // stopping on the first output can silently drop remaining slices.
    unsigned char* planes[3] = {};
    SBufferInfo info{};
    const DECODING_STATE state = dec->openh264->DecodeFrameNoDelay(
        decode_data, static_cast<int>(decode_size), planes, &info);
    if (state & dsOutOfMemory) return ESP_VC_ERR_NO_MEMORY;
    if (state & dsInvalidArgument) return ESP_VC_ERR_INVALID_ARG;
    if (state & dsDstBufNeedExpan) return ESP_VC_ERR_NO_MEMORY;

    out->pts = in->pts;
    out->dts = in->dts;
    out->decoded_size = 0;
    out->frame_type = ESP_VIDEO_CODEC_FRAME_TYPE_NONE;
    if (info.iBufferStatus != 1 || !planes[0] || !planes[1] || !planes[2]) {
        in->consumed = in->size;
        return ESP_VC_ERR_OK;
    }

    dec->open_info = info;
    dec->open_planes[0] = planes[0];
    dec->open_planes[1] = planes[1];
    dec->open_planes[2] = planes[2];
    dec->open_pending = true;
    dec->open_pending_idr = idr;
    dec->open_pending_pts = in->pts;
    dec->open_pending_dts = in->dts;
    dec->last_dec_data = in->data;
    dec->last_consume_size = in->size;
    esp_vc_err_t ret = copy_open_output(dec, out);
    if (ret == ESP_VC_ERR_BUF_NOT_ENOUGH) {
        // Keep OpenH264's decoded planes until the caller retries this input.
        dec->open_pending = true;
        dec->last_dec_data = in->data;
        dec->last_consume_size = in->size;
        return ret;
    }
    if (ret == ESP_VC_ERR_OK) in->consumed = in->size;
    return ret;
}

static esp_vc_err_t sw_h264_dec_open(esp_video_dec_cfg_t* cfg, esp_video_dec_handle_t* out)
{
    if (IS_SUPPORTED_VIDEO_FMT(cfg->out_fmt, sw_h264_outputs) == false) {
        ESP_LOGE(TAG, "Unsupported output format %s", esp_video_codec_get_pixel_fmt_str(cfg->out_fmt));
        return ESP_VC_ERR_NOT_SUPPORTED;
    }
    sw_h264_t* dec = video_codec_calloc_struct(sw_h264_t);
    VIDEO_CODEC_MEM_CHECK(dec);
    new (dec) sw_h264_t();
    esp_h264_dec_cfg_t tiny_cfg = {.pic_type = ESP_H264_RAW_FMT_I420};
    if (esp_h264_dec_sw_new(&tiny_cfg, &dec->tiny_handle) != ESP_H264_ERR_OK || !dec->tiny_handle) {
        dec->~sw_h264_t();
        esp_video_codec_free(dec);
        return ESP_VC_ERR_NO_MEMORY;
    }
    if (esp_h264_dec_open(dec->tiny_handle) != ESP_H264_ERR_OK ||
        esp_h264_dec_sw_get_param_hd(dec->tiny_handle, &dec->tiny_param) != ESP_H264_ERR_OK) {
        esp_h264_dec_del(dec->tiny_handle);
        dec->~sw_h264_t();
        esp_video_codec_free(dec);
        return ESP_VC_ERR_FAIL;
    }
    *out = static_cast<esp_video_dec_handle_t>(dec);
    return ESP_VC_ERR_OK;
}

static esp_vc_err_t sw_h264_dec_decode(esp_video_dec_handle_t handle,
                                       esp_video_dec_in_frame_t* in,
                                       esp_video_dec_out_frame_t* out)
{
    sw_h264_t* dec = static_cast<sw_h264_t*>(handle);
    if (dec->open_active) return decode_openh264(dec, in, out);

    if (dec->tiny_pending && dec->last_dec_data == in->data) {
        const uint32_t need = dec->tiny_out.out_size;
        if (!out->data || out->size < need) return ESP_VC_ERR_BUF_NOT_ENOUGH;
        memcpy(out->data, dec->tiny_out.outbuf, need);
        out->pts = dec->tiny_out.pts;
        out->dts = dec->tiny_out.dts;
        out->decoded_size = need;
        out->frame_type = dec->tiny_pending_idr ? ESP_VIDEO_CODEC_FRAME_TYPE_IDR : ESP_VIDEO_CODEC_FRAME_TYPE_P;
        in->consumed = dec->last_consume_size;
        dec->tiny_out.out_size = 0;
        dec->tiny_pending = false;
        dec->last_dec_data = nullptr;
        return ESP_VC_ERR_OK;
    }

    const uint8_t* data = nullptr;
    size_t size = 0;
    if (!prepare_annexb(dec, in->data, in->size, &data, &size)) {
        in->consumed = in->size;
        out->decoded_size = 0;
        return ESP_VC_ERR_OK;
    }
    cache_h264_params(dec, data, size);
    const uint8_t current_profile = detect_sps_profile(data, size);
    if (current_profile) dec->profile_idc = current_profile;
    esp_h264_dec_in_frame_t tiny_in{};
    tiny_in.pts = in->pts;
    tiny_in.raw_data.buffer = const_cast<uint8_t*>(data);
    tiny_in.raw_data.len = static_cast<uint32_t>(size);
    const esp_h264_err_t tiny_ret = esp_h264_dec_process(dec->tiny_handle, &tiny_in, &dec->tiny_out);
    if (tiny_ret != ESP_H264_ERR_OK) {
        const uint8_t profile = dec->profile_idc;
        if (profile && profile != 66) {
            ESP_LOGW(TAG, "tinyH264 rejected profile_idc=%u (err=%d); switching to OpenH264",
                     profile, static_cast<int>(tiny_ret));
            if (!open_openh264(dec)) return ESP_VC_ERR_NO_MEMORY;
            return decode_openh264(dec, in, out);
        }
        if (tiny_ret == ESP_H264_ERR_OVERFLOW || tiny_ret == ESP_H264_ERR_MEM) {
            ESP_LOGE(TAG, "tinyH264 ran out of decode capacity for Baseline/unknown profile");
            return ESP_VC_ERR_NO_MEMORY;
        }
        ESP_LOGE(TAG, "tinyH264 decode failed (%d), SPS profile_idc=%u", static_cast<int>(tiny_ret), profile);
        return ESP_VC_ERR_FAIL;
    }

    out->pts = dec->tiny_out.pts;
    out->dts = dec->tiny_out.dts;
    out->decoded_size = 0;
    out->frame_type = ESP_VIDEO_CODEC_FRAME_TYPE_NONE;
    if (dec->tiny_out.out_size > 0) {
        const uint32_t need = dec->tiny_out.out_size;
        if (!out->data || out->size < need) {
            dec->last_dec_data = in->data;
            dec->last_consume_size = tiny_in.consume;
            dec->tiny_pending = true;
            dec->tiny_pending_idr = dec->tiny_out.frame_type == ESP_H264_FRAME_TYPE_IDR;
            return ESP_VC_ERR_BUF_NOT_ENOUGH;
        }
        memcpy(out->data, dec->tiny_out.outbuf, need);
        out->decoded_size = need;
        out->frame_type = dec->tiny_out.frame_type == ESP_H264_FRAME_TYPE_IDR ?
                          ESP_VIDEO_CODEC_FRAME_TYPE_IDR : ESP_VIDEO_CODEC_FRAME_TYPE_P;
        dec->tiny_out.out_size = 0;
        in->consumed = tiny_in.consume;
    } else {
        in->consumed = tiny_in.consume;
    }
    return ESP_VC_ERR_OK;
}

static esp_vc_err_t sw_h264_dec_get_frame_info(esp_video_dec_handle_t handle,
                                               esp_video_codec_frame_info_t* info)
{
    sw_h264_t* dec = static_cast<sw_h264_t*>(handle);
    if (dec->open_active) {
        info->res.width = dec->width;
        info->res.height = dec->height;
        return ESP_VC_ERR_OK;
    }
    esp_h264_resolution_t res{};
    esp_h264_dec_get_resolution(dec->tiny_param, &res);
    info->res.width = res.width;
    info->res.height = res.height;
    return ESP_VC_ERR_OK;
}

static esp_vc_err_t sw_h264_dec_set(esp_video_dec_handle_t, esp_video_dec_set_type_t, void*, uint32_t)
{
    return ESP_VC_ERR_NOT_SUPPORTED;
}

static esp_vc_err_t sw_h264_dec_close(esp_video_dec_handle_t handle)
{
    sw_h264_t* dec = static_cast<sw_h264_t*>(handle);
    if (!dec) return ESP_VC_ERR_INVALID_ARG;
    if (dec->tiny_handle) {
        esp_h264_dec_close(dec->tiny_handle);
        esp_h264_dec_del(dec->tiny_handle);
        dec->tiny_handle = nullptr;
    }
    if (dec->openh264) {
        dec->openh264->Uninitialize();
        WelsDestroyDecoder(dec->openh264);
        dec->openh264 = nullptr;
    }
    dec->~sw_h264_t();
    esp_video_codec_free(dec);
    return ESP_VC_ERR_OK;
}

esp_vc_err_t esp_video_dec_register_sw_h264(void)
{
    esp_video_codec_desc_t desc = {
        .codec_type = ESP_VIDEO_CODEC_TYPE_H264,
        .codec_cc = ESP_VIDEO_DEC_SW_H264_TAG,
    };
    const static esp_video_dec_ops_t ops = {
        .get_caps = sw_h264_dec_get_caps,
        .open = sw_h264_dec_open,
        .decode = sw_h264_dec_decode,
        .get_frame_info = sw_h264_dec_get_frame_info,
        .set = sw_h264_dec_set,
        .close = sw_h264_dec_close,
    };
    return esp_video_dec_register(&desc, &ops);
}

esp_vc_err_t esp_video_dec_unregister_sw_h264(void)
{
    esp_video_codec_desc_t desc = {
        .codec_type = ESP_VIDEO_CODEC_TYPE_H264,
        .codec_cc = ESP_VIDEO_DEC_SW_H264_TAG,
    };
    return esp_video_dec_unregister(&desc);
}
