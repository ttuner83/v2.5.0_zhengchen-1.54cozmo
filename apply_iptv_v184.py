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
if s.count(render_old) != 1: raise SystemExit("video render fps anchor mismatch")
s = s.replace(render_old, "esp_video_render_cfg_t render_cfg = {.pool = video_pool_, .fps = 8};", 1)

# 2) Keep the probe frame: it can be the first AUD/SPS/PPS needed by the decoder.
old = '''    ret = esp_extractor_parse_stream(extractor);
    if (ret != ESP_EXTRACTOR_ERR_OK) {
        ESP_LOGE(TAG, "HLS stream parse failed: %d", static_cast<int>(ret));
        esp_extractor_close(extractor);
        esp_hls_extractor_io_cfg_deinit(cfg);
        return false;
    }
'''
new = '''    {
        std::lock_guard<std::mutex> lock(hls_handle_mutex_);
        hls_cfg_ = cfg;
        hls_extractor_ = extractor;
    }
    // Publish the handle before parse/probe so a channel switch can abort a
    // slow network read instead of waiting for the full 15-second probe.
    ret = esp_extractor_parse_stream(extractor);
    if (ret != ESP_EXTRACTOR_ERR_OK) {
        ESP_LOGE(TAG, "HLS stream parse failed: %d", static_cast<int>(ret));
        CloseHlsExtractor();
        return false;
    }
'''
if s.count(old) != 1: raise SystemExit("parse_stream block mismatch")
s = s.replace(old, new, 1)
# Replace extractor/cfg local cleanup pairs only inside OpenHlsExtractor with owned close.
start = s.index("bool ZhengchenIptv::OpenHlsExtractor")
end = s.index("void ZhengchenIptv::CloseHlsExtractor", start)
chunk = s[start:end]
chunk = chunk.replace("esp_extractor_close(extractor);\n            esp_hls_extractor_io_cfg_deinit(cfg);", "CloseHlsExtractor();")
chunk = chunk.replace("esp_extractor_close(extractor);\n        esp_hls_extractor_io_cfg_deinit(cfg);", "CloseHlsExtractor();")
old_probe = '''    // Discard the probe frame; it has served its purpose of priming PMT discovery.
    esp_extractor_release_frame(extractor, &probe_frame);
'''
new_probe = '''    // Preserve and replay the priming frame. The first video packet may carry
    // AUD/SPS/PPS required by the H.264 decoder; dropping it loses decoder state.
    hls_pending_frame_.assign(probe_frame.frame_buffer,
                              probe_frame.frame_buffer + probe_frame.frame_size);
    hls_pending_stream_type_ = static_cast<uint8_t>(probe_frame.stream_type);
    hls_pending_pts_ = probe_frame.pts;
    hls_pending_valid_ = true;
    ESP_LOGI(TAG, "Preserved HLS probe frame for decoder: type=%u bytes=%lu pts=%lu",
             static_cast<unsigned>(hls_pending_stream_type_),
             static_cast<unsigned long>(hls_pending_frame_.size()),
             static_cast<unsigned long>(hls_pending_pts_));
    esp_extractor_release_frame(extractor, &probe_frame);
'''
if chunk.count(old_probe) != 1: raise SystemExit("probe release block mismatch")
chunk = chunk.replace(old_probe, new_probe, 1)
# Remove final publish; it is now published immediately after open.
old_final = '''    {
        std::lock_guard<std::mutex> lock(hls_handle_mutex_);
        hls_cfg_ = cfg;
        hls_extractor_ = extractor;
    }
    return true;
'''
if chunk.count(old_final) != 1: raise SystemExit("final extractor publish block mismatch")
chunk = chunk.replace(old_final, "    return true;\n", 1)
s = s[:start] + chunk + s[end:]
probe_loop = "for (uint32_t waited_ms = 0; waited_ms < 15000; waited_ms += 20) {"
if s.count(probe_loop) != 1: raise SystemExit("HLS probe loop anchor mismatch")
s = s.replace(probe_loop, "for (uint32_t waited_ms = 0; waited_ms < 15000 && !hls_stop_requested_.load(); waited_ms += 20) {", 1)

# 3) Bounded player stop: stop PREPARING immediately; never wait six seconds first.
start = s.index("bool ZhengchenIptv::StopPlayerAndWait")
end = s.index("bool ZhengchenIptv::OpenHlsExtractor", start)
stop_func = r'''bool ZhengchenIptv::StopPlayerAndWait(uint32_t prepare_wait_ms) {
    (void)prepare_wait_ms;
    if (!player_) return true;
    esp_player_state_t state = ESP_PLAYER_STATE_IDLE;
    if (esp_player_get_state(player_, &state) != ESP_PLAYER_ERR_OK) {
        ESP_LOGW(TAG, "Could not query player state before stop");
        return false;
    }
    ESP_LOGI(TAG, "Immediate player stop: state=%d active=%d", static_cast<int>(state), (int)active_.load());
    if (state == ESP_PLAYER_STATE_IDLE || state == ESP_PLAYER_STATE_STOPPED ||
        state == ESP_PLAYER_STATE_FINISHED || state == ESP_PLAYER_STATE_ERROR) return true;
    const esp_player_err_t stop_err = esp_player_stop(player_);
    if (stop_err != ESP_PLAYER_ERR_OK) {
        ESP_LOGW(TAG, "esp_player_stop failed: %d", static_cast<int>(stop_err));
        return false;
    }
    for (uint32_t waited = 0; waited < 3000; waited += 50) {
        if (esp_player_get_state(player_, &state) != ESP_PLAYER_ERR_OK) break;
        if (state == ESP_PLAYER_STATE_STOPPED || state == ESP_PLAYER_STATE_FINISHED ||
            state == ESP_PLAYER_STATE_ERROR || state == ESP_PLAYER_STATE_IDLE) {
            vTaskDelay(pdMS_TO_TICKS(100));
            return true;
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
    ESP_LOGW(TAG, "Player did not reach terminal state after 3 seconds (state=%d)", static_cast<int>(state));
    return false;
}

'''
s = s[:start] + stop_func + s[end:]

# 4) Player errors are terminal for the current channel; the next channel may recover.
old = '''            case ESP_PLAYER_EVENT_ERROR:
                // Keep the IPTV page awake so the user can retry/switch channels.
                self->active_.store(true);
                Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
                ZhengchenWebRadio::UpdateWifiPowerSave();
                self->SetUi(true, "Ошибка потока");
                break;
'''
new = '''            case ESP_PLAYER_EVENT_ERROR:
                // Do not keep a failed decoder session marked as active.
                self->player_error_.store(true);
                self->active_.store(false);
                Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
                ZhengchenWebRadio::UpdateWifiPowerSave();
                self->SetUi(true, "Ошибка потока — переключите канал");
                break;
'''
if s.count(old) != 1: raise SystemExit("PlayerEvent ERROR case mismatch")
s = s.replace(old, new, 1)

# 5) Reader: replay probe, normalize H.264 framing, cache SPS/PPS, stop quickly.
start = s.index("void ZhengchenIptv::HlsReaderLoop()")
end = s.index("bool ZhengchenIptv::StopHlsReaderAndWait", start)
reader = r'''void ZhengchenIptv::HlsReaderLoop() {
    unsigned reconnects = 0;
    uint32_t audio_frames = 0;
    uint32_t video_frames = 0;
    uint32_t bad_video_frames =0;
    uint32_t last_heap_log_ms = 0;
    std::vector<uint8_t> normalized_video;
    std::vector<uint8_t> cached_sps;
    std::vector<uint8_t> cached_pps;
    normalized_video.reserve(32 * 1024);
    LogIptvHeap("hls-reader-start");

    while (!hls_stop_requested_.load() && !player_error_.load()) {
        esp_extractor_handle_t extractor = nullptr;
        {
            std::lock_guard<std::mutex> lock(hls_handle_mutex_);
            extractor = hls_extractor_;
        }
        if (!extractor) break;

        esp_extractor_frame_info_t frame{};
        bool is_pending_probe = false;
        esp_extractor_err_t read_ret = ESP_EXTRACTOR_ERR_OK;
        if (hls_pending_valid_ && !hls_pending_frame_.empty()) {
            is_pending_probe = true;
            frame.stream_type = static_cast<esp_extractor_stream_type_t>(hls_pending_stream_type_);
            frame.frame_buffer = hls_pending_frame_.data();
            frame.frame_size = static_cast<uint32_t>(hls_pending_frame_.size());
            frame.pts = hls_pending_pts_;
            hls_pending_valid_ = false;
            ESP_LOGI(TAG, "Submitting preserved HLS probe frame first");
        } else {
            read_ret = esp_extractor_read_frame(extractor, &frame);
        }

        const uint32_t now_ms = static_cast<uint32_t>(esp_log_timestamp());
        if (now_ms - last_heap_log_ms >= 10000) {
            LogIptvHeap("hls-reader-running");
            last_heap_log_ms = now_ms;
        }
        if (read_ret == ESP_EXTRACTOR_ERR_OK) {
            if (!frame.frame_buffer || frame.frame_size == 0) {
                if (!is_pending_probe) esp_extractor_release_frame(extractor, &frame);
                ESP_LOGW(TAG, "HLS extractor returned an empty frame");
                continue;
            }
            const bool audio_frame = frame.stream_type == ESP_EXTRACTOR_STREAM_TYPE_AUDIO;
            if (audio_frame && audio_frames < 3) {
                ESP_LOGI(TAG, "A_HLS_EXTRACTOR audio frame #%lu bytes=%lu pts=%lu",
                         static_cast<unsigned long>(audio_frames + 1),
                         static_cast<unsigned long>(frame.frame_size),
                         static_cast<unsigned long>(frame.pts));
            }
            if (!audio_frame) {
                char hex[49] = {};
                const size_t dump = std::min<size_t>(16, frame.frame_size);
                for (size_t i = 0; i < dump; ++i)
                    snprintf(hex + i * 3, sizeof(hex) - i * 3, "%02X ", frame.frame_buffer[i]);
                ESP_LOGI(TAG, "A_HLS_EXTRACTOR video #%lu bytes=%lu pts=%lu head=%s",
                         static_cast<unsigned long>(video_frames + 1),
                         static_cast<unsigned long>(frame.frame_size),
                         static_cast<unsigned long>(frame.pts), hex);
            }
            if (audio_frame) ++audio_frames; else ++video_frames;

            const uint8_t* submit_data = frame.frame_buffer;
            uint32_t submit_size = frame.frame_size;
            bool idr = false;
            if (!audio_frame && hls_video_info_.video_info.format == ESP_EXTRACTOR_VIDEO_FORMAT_H264) {
                if (!NormalizeH264Input(frame.frame_buffer, frame.frame_size, normalized_video,
                                        cached_sps, cached_pps, &idr)) {
                    if (!is_pending_probe) esp_extractor_release_frame(extractor, &frame);
                    ++bad_video_frames;
                    ESP_LOGW(TAG, "Skipped malformed H.264 frame #%lu (size=%lu)",
                             static_cast<unsigned long>(bad_video_frames),
                             static_cast<unsigned long>(frame.frame_size));
                    if (bad_video_frames >= 12) {
                        ESP_LOGE(TAG, "Too many malformed H.264 frames; ending this channel safely");
                        break;
                    }
                    continue;
                }
                bad_video_frames = 0;
                submit_data = normalized_video.data();
                submit_size = static_cast<uint32_t>(normalized_video.size());
                if (video_frames <= 12 || idr) {
                    ESP_LOGI(TAG, "H.264 normalized: bytes=%lu SPS=%u PPS=%u IDR=%u",
                             static_cast<unsigned long>(submit_size),
                             cached_sps.empty() ? 0U : 1U, cached_pps.empty() ? 0U : 1U, idr ? 1U : 0U);
                }
            }

            esp_player_frame_t input{};
            input.track_type = audio_frame ? ESP_PLAYER_TRACK_TYPE_AUDIO : ESP_PLAYER_TRACK_TYPE_VIDEO;
            input.data = const_cast<uint8_t*>(submit_data);
            input.data_len = submit_size;
            input.pts = frame.pts;
            esp_player_err_t submit_ret = ESP_PLAYER_ERR_TIMEOUT;
            // Keep channel changes responsive: each wait is short and abort-aware.
            for (int retry = 0; retry < 30 && !hls_stop_requested_.load() && !player_error_.load(); ++retry) {
                submit_ret = esp_player_submit_frame(player_, &input, 100);
                if (submit_ret != ESP_PLAYER_ERR_TIMEOUT) break;
                vTaskDelay(pdMS_TO_TICKS(5));
            }
            if (!is_pending_probe) esp_extractor_release_frame(extractor, &frame);
            hls_pending_frame_.clear();
            if (hls_stop_requested_.load() || player_error_.load()) break;
            if (submit_ret != ESP_PLAYER_ERR_OK) {
                ESP_LOGE(TAG, "HLS frame submit failed: %d (audio=%lu video=%lu)",
                         static_cast<int>(submit_ret), static_cast<unsigned long>(audio_frames),
                         static_cast<unsigned long>(video_frames));
                LogIptvHeap("hls-submit-failed");
                break;
            }
            reconnects = 0;
            continue;
        }
        if (read_ret == ESP_EXTRACTOR_ERR_WAITING_OUTPUT) {
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (read_ret == ESP_EXTRACTOR_ERR_SKIPPED) {
            ESP_LOGW(TAG, "HLS extractor skipped an oversized frame (pool=%lu)",
                     static_cast<unsigned long>(kHlsExtractorPoolSize));
            continue;
        }
        if (read_ret == ESP_EXTRACTOR_ERR_EOS) {
            ESP_LOGI(TAG, "HLS stream reached EOS");
            if (hls_audio_enabled_) {
                esp_player_frame_t eos{};
                eos.track_type = ESP_PLAYER_TRACK_TYPE_AUDIO;
                eos.eos = true;
                esp_player_submit_frame(player_, &eos, 100);
            }
            if (hls_video_enabled_) {
                esp_player_frame_t eos{};
                eos.track_type = ESP_PLAYER_TRACK_TYPE_VIDEO;
                eos.eos = true;
                esp_player_submit_frame(player_, &eos, 100);
            }
            break;
        }
        if (hls_stop_requested_.load() || player_error_.load() || read_ret == ESP_EXTRACTOR_ERR_ABORTED) break;

        ESP_LOGW(TAG, "HLS read failed: %d; reconnect attempt %u (audio=%lu video=%lu)",
                 static_cast<int>(read_ret), reconnects + 1,
                 static_cast<unsigned long>(audio_frames), static_cast<unsigned long>(video_frames));
        LogIptvHeap("hls-read-failed");
        CloseHlsExtractor();
        if (++reconnects > 5) {
            ESP_LOGE(TAG, "HLS reconnect limit reached");
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(250U * reconnects));
        if (hls_stop_requested_.load()) break;
        if (!OpenHlsExtractor(hls_url_, true)) continue;
        ESP_LOGI(TAG, "HLS extractor reconnected; replaying priming frame");
    }

    if (!hls_stop_requested_.load()) {
        active_.store(false);
        SetUi(true, player_error_.load() ? "Ошибка декодера — переключите канал" : "Поток прерван");
        Application::GetInstance().GetAudioService().SetExternalOutputActive(false);
        ZhengchenWebRadio::UpdateWifiPowerSave();
    }
    ESP_LOGI(TAG, "A_HLS_EXTRACTOR reader ended: audio_frames=%lu video_frames=%lu bad_video=%lu",
             static_cast<unsigned long>(audio_frames), static_cast<unsigned long>(video_frames),
             static_cast<unsigned long>(bad_video_frames));
    hls_reader_done_.store(true);
}

'''
s = s[:start] + reader + s[end:]

# 6) Short abort wait and bounded submit; clear channel state on each start.
s = s.replace("StopHlsReaderAndWait(15000)", "StopHlsReaderAndWait(3500)")
s = s.replace("if (!StopHlsReaderAndWait(3500)) {", "if (!StopHlsReaderAndWait(3500)) {")
s = s.replace("if (!StopPlayerAndWait(6000)) {", "if (!StopPlayerAndWait(0)) {")
s = s.replace("    StopPlayerAndWait(6000);", "    StopPlayerAndWait(0);")
old_release = '''void ZhengchenIptv::ReleasePlayer() {
    StopHlsReaderAndWait(3500);
    if (player_) { esp_player_set_event_cb(player_, nullptr, nullptr); esp_player_deinit(player_); player_ = nullptr; }
'''
new_release = '''void ZhengchenIptv::ReleasePlayer() {
    // A reader task owns `this`; never free shared resources while it can still
    // touch the extractor. Stop decoder input and wait for a confirmed exit.
    while (!StopHlsReaderAndWait(1000)) {
        StopPlayerAndWait(0);
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    StopPlayerAndWait(0);
    if (player_) { esp_player_set_event_cb(player_, nullptr, nullptr); esp_player_deinit(player_); player_ = nullptr; }
'''
if s.count(old_release) != 1: raise SystemExit("ReleasePlayer anchor mismatch")
s = s.replace(old_release, new_release, 1)
old_done = '''        hls_reader_task_ = nullptr;
        CloseHlsExtractor();
        if (hls_io_pool_) {
'''
new_done = '''        hls_reader_task_ = nullptr;
        CloseHlsExtractor();
        hls_pending_frame_.clear();
        hls_pending_valid_ = false;
        if (hls_io_pool_) {
'''
if s.count(old_done) != 1: raise SystemExit("reader done cleanup anchor mismatch")
s = s.replace(old_done, new_done, 1)
old_wait = '''    hls_reader_task_ = nullptr;
    CloseHlsExtractor();
    if (hls_io_pool_) {
'''
new_wait = '''    hls_reader_task_ = nullptr;
    CloseHlsExtractor();
    hls_pending_frame_.clear();
    hls_pending_valid_ = false;
    if (hls_io_pool_) {
'''
if s.count(old_wait) != 1: raise SystemExit("reader postwait cleanup anchor mismatch")
s = s.replace(old_wait, new_wait, 1)
old_bad = '''                    if (!is_pending_probe) esp_extractor_release_frame(extractor, &frame);
                    ++bad_video_frames;
'''
new_bad = '''                    if (!is_pending_probe) esp_extractor_release_frame(extractor, &frame);
                    else hls_pending_frame_.clear();
                    ++bad_video_frames;
'''
if s.count(old_bad) != 1: raise SystemExit("malformed frame cleanup anchor mismatch")
s = s.replace(old_bad, new_bad, 1)
old = '''    hls_stop_requested_.store(false);
    hls_reader_done_.store(true);
    CloseHlsExtractor();
'''
new = '''    hls_stop_requested_.store(false);
    player_error_.store(false);
    hls_pending_frame_.clear();
    hls_pending_valid_ = false;
    hls_reader_done_.store(true);
    CloseHlsExtractor();
'''
if s.count(old) != 1: raise SystemExit("StartHlsChannel init anchor mismatch")
s = s.replace(old, new, 1)
# Change stop wait default safety guard: no forced deinit on active reader.
old = '''    if (!hls_reader_done_.load()) {
        ESP_LOGE(TAG, "HLS reader did not stop within %lu ms", static_cast<unsigned long>(timeout_ms));
        return false;
    }
'''
new = '''    if (!hls_reader_done_.load()) {
        ESP_LOGU(TAG, "HLS reader did not stop within %lu ms; keeping extractor/player memory intact", static_cast<unsigned long>(timeout_ms));
        return false;
    }
'''
if s.count(old) != 1: raise SystemExit("reader timeout block mismatch")
s = s.replace(old, new, 1)
# 7) Publish error flag on current session reset for native and A paths.
old = '''    const std::string& channel_name = channels_[index].name;
'''
new = '''    player_error_.store(false);
    const std::string& channel_name = channels_[index].name;
'''
if s.count(old) != 1: raise SystemExit("channel name anchor mismatch")
s = s.replace(old, new, 1)

# Expand the two OTA app slots for the ~170 KB OpenH264 fallback; assets retain 7.125 MB.
part = root / "partitions/v2/16m_zhengchen_iptv.csv"
if not part.is_file(): raise SystemExit(f"Missing Zhengchen partition table: {part}")
part_text = part.read_text(encoding="utf-8")
old_part = "ota_0,       app,  ota_0,    0x20000,   0x420000,\nota_1,       app,  ota_1,    0x440000,  0x420000,\nassets,      data, spiffs,   0x860000,  0x780000,\n"
new_part = "ota_0,       app,  ota_0,    0x20000,   0x460000,\nota_1,       app,  ota_1,    0x480000,  0x460000,\nassets,      data, spiffs,   0x8e0000,  0x700000,\n"
if part_text.count(old_part) != 1: raise SystemExit("Zhengchen IPTV partition layout anchor mismatch")
part.write_text(part_text.replace(old_part, new_part, 1), encoding="utf-8")

build_py = root / "scripts/build.py"
if not build_py.is_file(): raise SystemExit(f"Missing build script: {build_py}")
b = build_py.read_text(encoding="utf-8")
helper_marker = "def _configure_build(\n"
helper = 'def _patch_zhengchen_iptv_h264_decoder() -> None:\n    import runpy\n    runpy.run_path("iptv_patches/patch_managed_h264.py")\n\n\n'
if helper_marker not in b: raise SystemExit("Could not locate _configure_build() in scripts/build.py")
if "def _patch_zhengchen_iptv_h264_decoder" not in b:
    b = b.replace(helper_marker, helper + helper_marker, 1)
call_anchor = "    _patch_zhengchen_iptv_video_renderer()\n    _sync_vscode_target(target)\n"
call_new = "    _patch_zhengchen_iptv_video_renderer()\n    _patch_zhengchen_iptv_h264_decoder()\n    _run_idf(\"reconfigure\", preview=preview)\n    _sync_vscode_target(target)\n"
if call_anchor in b:
    b = b.replace(call_anchor, call_new, 1)
elif "    _patch_zhengchen_iptv_h264_decoder()" not in b:
    raise SystemExit("Could not wire H.264 patch after component resolution")
build_py.write_text(b, encoding="utf-8")

# Header fields.
anchor_h = "    std::atomic<bool> hls_stop_requested_{false};\n"
new_h = anchor_h + '''    std::atomic<bool> player_error_{false};
    std::vector<uint8_t> hls_pending_frame_;
    uint8_t hls_pending_stream_type_ = 0;
    uint32_t hls_pending_pts_ = 0;
    bool hls_pending_valid_ = false;
'''
if h.count(anchor_h) != 1: raise SystemExit("header state anchor mismatch")
h = h.replace(anchor_h, new_h, 1)

cc.write_text(s, encoding="utf-8")
hh.write_text(h, encoding="utf-8")
print("Applied IPTV v184: hybrid Baseline/Main/High H.264 decode, SPS/PPS normalization, replay probe frame, abortable reader and bounded channel stop")

# Bound UART diagnostics: only print the first twelve video payload headers.
final_source = cc.read_text(encoding="utf-8")
old_video_log = "if (!audio_frame) {"
new_video_log = "if (!audio_frame && video_frames < 12) {"
if final_source.count(old_video_log) == 1:
    final_source = final_source.replace(old_video_log, new_video_log, 1)
elif new_video_log not in final_source:
    raise SystemExit("Could not bound initial H.264 frame diagnostics")
cc.write_text(final_source, encoding="utf-8")

# Supply conservative source geometry if an HLS transport stream has no SPS metadata
# at probe time. The decoder will report the actual dimensions when SPS is decoded.
final_source = cc.read_text(encoding="utf-8")
meta_old = """        video_info.video_info.bitrate = info.bitrate;
    }

    LogIptvHeap(validate_format ? "hls-reconnect-metadata" : "hls-metadata-ready");"""
meta_new = """        video_info.video_info.bitrate = info.bitrate;
        if (video_info.video_info.width == 0 || video_info.video_info.height == 0) {
            ESP_LOGW(TAG, "HLS extractor reported no dimensions; using 368x288 fallback until H.264 SPS arrives");
            video_info.video_info.width = 368;
            video_info.video_info.height = 288;
        }
        if (video_info.video_info.fps == 0) video_info.video_info.fps = 8;
    }

    LogIptvHeap(validate_format ? "hls-reconnect-metadata" : "hls-metadata-ready");"""
if final_source.count(meta_old) == 1:
    final_source = final_source.replace(meta_old, meta_new, 1)
elif meta_new not in final_source:
    raise SystemExit("Could not add HLS zero-dimension fallback")
cc.write_text(final_source, encoding="utf-8")

# Guard the 240x180 renderer against zero-sized source metadata as well.
build_text = build_py.read_text(encoding="utf-8")
fit_anchor = "        uint32_t fit_w = 240;\\n        uint32_t fit_h = 180;\\n"
fit_new = "        if (src_rect.width == 0 || src_rect.height == 0) { src_rect.width = 368; src_rect.height = 288; }\\n" + fit_anchor
if build_text.count(fit_anchor) == 1:
    build_text = build_text.replace(fit_anchor, fit_new, 1)
elif fit_new not in build_text:
    raise SystemExit("Could not guard zero-sized source rect in renderer helper")
build_py.write_text(build_text, encoding="utf-8")
