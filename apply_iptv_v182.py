#!/usr/bin/env python3
"""IPTV v182: put genuinely low-resolution sources first and retire seeded HD test entries."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
cc = root / "main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc"
s = cc.read_text(encoding="utf-8")
anchor = """    for (const auto& candidate : candidates) add_candidate(candidate);
    for (const auto& candidate : sd_candidates) add_candidate(candidate);
}"""
if s.count(anchor) != 1:
    raise SystemExit(f"v182 insertion anchor expected once, got {s.count(anchor)}")

replacement = r'''    for (const auto& candidate : candidates) add_candidate(candidate);
    for (const auto& candidate : sd_candidates) add_candidate(candidate);

    // Remove only the known built-in HD demo entries; keep user-imported
    // playlists and all Direct HTTP test entries intact.
    const char* obsolete_hd_names[] = {
        "[EXT] Звезда HD — HLS/TS Extractor",
        "[EXT] Мир HD — HLS/TS Extractor",
        "[EXT] Россия 1 HD — HLS/TS Extractor",
        "[NATIVE] Вместе-РФ HD — native HLS",
        "[NATIVE] Первый канал HD — native HLS",
        "[HTTP] Рен ТВ HD — direct HTTP/auto",
    };
    channels_.erase(std::remove_if(channels_.begin(), channels_.end(),
        [&](const Channel& item) {
            for (const char* name : obsolete_hd_names)
                if (item.name == name) return true;
            return false;
        }), channels_.end());

    // First page of the channel list is deliberately the lowest-bitrate
    // candidates, not a second copy of the old HD catalogue. Resolution
    // labels are playlist metadata; actual bitrate is measured by the device.
    const Channel low_candidates[] = {
        {"[EXT][SD288] Красная линия 288p — extractor A", "http://s55766.cdn.ngenix.net/s55766-media-origin/rline_low/index.m3u8"},
        {"[EXT][SD360] Россия 1 (Чита) 360p — extractor A", "http://tv-online.gtrkchita.ru:8080/hls/r1-chita_360p.m3u8"},
        {"[EXT][SD360] Телплюс ТВ 360p — extractor A [не 24/7]", "https://streaming.astrakhan.ru/telplushd/playlist.m3u8"},
        {"[EXT][SD406] К16 406p — extractor A [не 24/7]", "http://serv25.vintera.tv:8081/test/k16/playlist.m3u8"},
        {"[EXT][SD480] ТВ Центр 480p — extractor A", "https://tvc-hls.cdnvideo.ru/tvc-res/smil:vd9221.smil/playlist.m3u8"},
        {"[EXT][SD560] РБК 560p — extractor A", "http://92.50.128.180/utv/1358/index.m3u8"},
        {"[EXT][SD576] Россия 1 SD — extractor A", "http://109.207.243.18/2/index.m3u8"},
        {"[EXT][SD576] Россия 24 — extractor A", "http://31.148.5.241/kanal_7/index.m3u8"},
        {"[EXT][SD576] Россия К — extractor A", "http://31.148.5.241/kanal_6/index.m3u8"},
        {"[EXT][SD576] 2x2 — extractor A", "http://176.118.197.101/2x2/index.m3u8"},
        {"[NATIVE][SD288] Красная линия 288p — native HLS B", "http://s55766.cdn.ngenix.net/s55766-media-origin/rline_low/index.m3u8"},
        {"[NATIVE][SD360] Россия 1 (Чита) 360p — native HLS B", "http://tv-online.gtrkchita.ru:8080/hls/r1-chita_360p.m3u8"},
        {"[NATIVE][SD360] Телплюс ТВ 360p — native HLS B [не 24/7]", "https://streaming.astrakhan.ru/telplushd/playlist.m3u8"},
        {"[NATIVE][SD406] К16 406p — native HLS B [не 24/7]", "http://serv25.vintera.tv:8081/test/k16/playlist.m3u8"},
        {"[NATIVE][SD480] ТВ Центр 480p — native HLS B", "https://tvc-hls.cdnvideo.ru/tvc-res/smil:vd9221.smil/playlist.m3u8"},
        {"[NATIVE][SD560] РБК 560p — native HLS B", "http://92.50.128.180/utv/1358/index.m3u8"},
        {"[NATIVE][SD576] Россия 1 SD — native HLS B", "http://109.207.243.18/2/index.m3u8"},
        {"[NATIVE][SD576] Россия 24 — native HLS B", "http://31.148.5.241/kanal_7/index.m3u8"},
        {"[NATIVE][SD576] Россия К — native HLS B", "http://31.148.5.241/kanal_6/index.m3u8"},
        {"[NATIVE][SD576] 2x2 — native HLS B", "http://176.118.197.101/2x2/index.m3u8"},
    };
    size_t inserted = 0;
    for (const auto& candidate : low_candidates) {
        const bool exists = std::any_of(channels_.begin(), channels_.end(),
            [&](const Channel& item) { return item.name == candidate.name; });
        if (!exists && channels_.size() < kMaxChannels) {
            channels_.insert(channels_.begin() + inserted, candidate);
            ++inserted;
        }
    }
}'''
s = s.replace(anchor, replacement, 1)
cc.write_text(s, encoding="utf-8")
print("Applied IPTV v182: low-resolution test group moved to the top; known built-in HD demos removed; Direct HTTP entries preserved")
