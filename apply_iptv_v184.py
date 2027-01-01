#!/usr/bin/env python3
"""IPTV v184: H.264 Annex-B normalization, preserve priming frame, bounded reader/player stop."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
base = root / "main/boards/zhengchen/1.54tft-wifi"
cc = base / "zhengchen_iptv.cc"
hh = base / "zhengchen_iptv.h"
if not cc.is_file() or not hh.is_file():
    raise SystemExit(f"Missing Zhengchen IPTV sources under {base}")
s = cc.read_text(encoding="utf-8")
h = hh.read_text(encoding="utf-8")
patch_dir = root / "iptv_patches"
patch_dir.mkdir(parents=True, exist_ok=True)
for patch_name in ("esp_video_dec_sw_h264.cpp", "patch_managed_h264.py"):
    patch_file = Path(__file__).with_name(patch_name)
    if not patch_file.is_file():
        raise SystemExit(f"Missing v184 decoder patch file: {patch_file}")
    (patch_dir / patch_name).write_text(patch_file.read_text(encoding="utf-8"), encoding="utf-8")
inc = "#include <cstring>\n"
if s.count(inc) != 1: raise SystemExit("include anchor mismatch")
s = s.replace(inc, inc + "#include <cstdio>\n#include <iterator>\n", 1)

# 1) Add a bounded Annex-B normalizer. The TS extractor can return individual
# NAL units (including SPS/PPS) rather than a single Annex-B access unit.
anchor = "constexpr uint16_t kHlsOutputAlignment = 64;\n"
helper = r'''constexpr uint16_t kHlsOutputAlignment = 64;

static bool H264ValidNalHeader(uint8_t value) {
    const uint8_t type = value & 0x1f;
    return (value & 0x80) == 0 && type >= 1 && type <= 23;
}

static size_t H264FindStartCode(const uint8_t* data, size_t size, size_t from, size_t* code_len) {
    for (size_t i = from; i + 3 <= size; ++i) {
        if (data[i] == 0 && data[i + 1] == 0) {
            if (data[i + 2] == 1) { *code_len = 3; return i; }
            if (i + 4 <= size && data[i + 2] == 0 && data[i + 3] == 1) { *code_len = 4; return i; }
        }
    }
    return size;
}

static bool NormalizeH264Input(const uint8_t* data, size_t size,
                               std::vector<uint8_t>& out,
                               std::vector<uint8_t>& cached_sps,
                               std::vector<uint8_t>& cached_pps,
                               bool* was_idr) {
    static const uint8_t kStartCode[] = {0, 0, 0, 1};
    if (was_idr) *was_idr = false;
    out.clear();
    if (!data || size == 0 || size > 256 * 1024) return false;

    size_t code_len = 0;
    const size_t first_code = H264FindStartCode(data, size, 0, &code_len);
    if (first_code < size) {
        out.insert(out.end(), data + first_code, data + size);
    } else if (size >= 5) {
        // Also accept common four-byte AVCC length-prefixed NAL sequences.
        size_t pos = 0;
        bool avcc_ok = true;
        std::vector<uint8_t> converted;
        converted.reserve(size + 16);
        while (pos + 4 < size) {
            const uint32_t nal_len = (static_cast<uint32_t>(data[pos]) << 24) |
                                     (static_cast<uint32_t>(data[pos + 1]) << 16) |
                                     (static_cast<uint32_t>(data[pos + 2]) << 8) |
                                     static_cast<uint32_t>(data[pos + 3]);
            pos += 4;
            if (nal_len == 0 || nal_len > size - pos || !H264ValidNalHeader(data[pos])) {
                avcc_ok = false;
                break;
            }
            converted.insert(converted.end(), std::begin(kStartCode), std::end(kStartCode));
            converted.insert(converted.end(), data + pos, data + pos + nal_len);
            pos += nal_len;
        }
        if (avcc_ok && pos == size && !converted.empty()) out.swap(converted);
        else if (H264ValidNalHeader(data[0])) {
            // TS elementary stream may expose a single NAL without its start code.
            out.insert(out.end(), std::begin(kStartCode), std::end(kStartCode));
            out.insert(out.end(), data, data + size);
        } else {
            return false;
        }
    } else if (H264ValidNalHeader(data[0])) {
        out.insert(out.end(), std::begin(kStartCode), std::end(kStartCode));
        out.insert(out.end(), data, data + size);
    } else {
        return false;
    }
            converted.insert(converted.end(), std::begin(kStartCode), std::end(kStartCode));
            converted.insert(converted.end(), data + pos, data + pos + nal_len);
            pos += nal_len;
        }
        if (avcc_ok && pos == size && !converted.empty()) out.swap(converted);
        else if (H264ValidNalHeader(data[0])) {
            // TS elementary stream may expose a single NAL without its start code.
            out.insert(out.end(), std::begin(kStartCode), std::end(kStartCode));
            out.insert(out.end(), data, data + size);
        } else {
            return false;
        }
    } else if (H264ValidNalHeader(data[0])) {
        out.insert(out.end(), std::begin(kStartCode), std::end(kStartCode));
        out.insert(out.end(), data, data + size);
    } else {
        return false;
    }

    bool has_sps = false;
    bool has_pps = false;
    bool idr = false;
    size_t pos = 0;
    while (pos < out.size()) {
        size_t sc_len = 0;
        const size_t sc = H264FindStartCode(out.data(), out.size(), pos, &sc_len);
        if (sc >= out.size()) break;
        const size_t nal_start = sc + sc_len;
        size_t next_len = 0;
        const size_t next_sc = H264FindStartCode(out.data(), out.size(), nal_start, &next_len);
        size_t nal_end = next_sc < out.size() ? next_sc : out.size();
        while (nal_end > nal_start && out[nal_end - 1] == 0) --nal_end;
        if (nal_end > nal_start && H264ValidNalHeader(out[nal_start])) {
            const uint8_t type = out[nal_start] & 0x1f;
            if (type == 7) {
                has_sps = true;
                if (nal_start + 3 < nal_end) {
                    ESP_LOGI(TAG, "H.264 SPS profile_idc=%u constraints=0x%02X level_idc=%u",
                             static_cast<unsigned>(out[nal_start + 1]),
                             static_cast<unsigned>(out[nal_start + 2]),
                             static_cast<unsigned>(out[nal_start + 3]));
                }
                if (nal_end - sc <= 1024) cached_sps.assign(out.begin() + sc, out.begin() + nal_end);
            } else if (type == 8) {
                has_pps = true;
                if (nal_end - sc <= 1024) cached_pps.assign(out.begin() + sc, out.begin() + nal_end);
            } else if (type == 5) {
                idr = true;
            }
        }
        if (next_sc >= out.size()) break;
        pos = next_sc;
    }

    // A live HLS join may begin at an IDR after the playlist's SPS/PPS packets.
    // Reinsert the most recently observed parameter sets before that IDR.
    if (idr && ((!has_sps && !cached_sps.empty()) || (!has_pps && !cached_pps.empty()))) {
        std::vector<uint8_t> with_params;
        with_params.reserve(cached_sps.size() + cached_pps.size() + out.size());
        if (!has_sps && !cached_sps.empty()) with_params.insert(with_params.end(), cached_sps.begin(), cached_sps.end());
        if (!has_pps && !cached_pps.empty()) with_params.insert(with_params.end(), cached_pps.begin(), cached_pps.end());
        with_params.insert(with_params.end(), out.begin(), out.end());
        out.swap(with_params);
    }
    if (was_idr) *was_idr = idr;
    return !out.empty();
}
'''
if s.count(anchor) != 1:
    raise SystemExit("Cannot locate HLS constants anchor")
s = s.replace(anchor, helper, 1)
render_old = "esp_video_render_cfg_t render_cfg = {.pool = video_pool_, .fps = 15};"