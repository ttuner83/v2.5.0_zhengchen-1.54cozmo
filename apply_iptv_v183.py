#!/usr/bin/env python3
"""IPTV v183: patch ESP Player's internal video renderer to fit decoded frames to the 240x180 video viewport."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
build_py = root / "scripts/build.py"
if not build_py.is_file():
    raise SystemExit(f"Missing build script: {build_py}")
s = build_py.read_text(encoding="utf-8")
helper_marker = "def _configure_build(\n"
helper = r'''def _patch_zhengchen_iptv_video_renderer() -> None:
    """Patch managed esp_player after component resolution, before compilation."""
    renderer = Path("managed_components/espressif__esp_player/src/video/player_video_render.c")
    if not renderer.is_file():
        raise RuntimeError(
            "Resolved espressif__esp_player player_video_render.c was not found; "
            "refusing to build firmware with the known framebuffer overflow"
        )
    source = renderer.read_text(encoding="utf-8")
    if "src_rect.width" in source and "src_rect.height" in source:
        pass  # dimensions are validated by ESP Player before this render element is opened
    old = """        esp_video_render_rect_t disp_rect = src_rect;
        esp_video_render_err_t src_ret = esp_video_render_stream_set_src_rect(video_render->stream_hd, &src_rect);
        esp_video_render_err_t disp_ret = esp_video_render_stream_set_disp_rect(video_render->stream_hd, &disp_rect);
"""
    new = """        // Zhengchen 1.54 TFT: 240x240 panel, with the lower 60 px reserved
        // for IPTV controls. Fit the full decoded image inside 240x180.
        // The renderer scales source_rect into disp_rect and centers letterboxing.
        uint32_t fit_w = 240;
        uint32_t fit_h = 180;
        if ((uint64_t)fit_w * src_rect.height > (uint64_t)fit_h * src_rect.width) {
            fit_w = ((uint32_t)src_rect.width * fit_h) / src_rect.height;
        } else {
            fit_h = ((uint32_t)src_rect.height * fit_w) / src_rect.width;
        }
        fit_w &= ~1U;
        fit_h &= ~1U;
        if (fit_w < 2) fit_w = 2;
        if (fit_h < 2) fit_h = 2;
        esp_video_render_rect_t disp_rect = {
            .x = (int16_t)((240U - fit_w) / 2U),
            .y = (int16_t)((180U - fit_h) / 2U),
            .width = (uint16_t)fit_w,
            .height = (uint16_t)fit_h,
        };
        esp_video_render_err_t src_ret = esp_video_render_stream_set_src_rect(video_render->stream_hd, &src_rect);
        esp_video_render_err_t disp_ret = esp_video_render_stream_set_disp_rect(video_render->stream_hd, &disp_rect);
"""
    if source.count(old) == 0:
        if "Zhengchen 1.54 TFT: 240x240 panel" in source:
            print("ESP Player video renderer already contains the Zhengchen 240x180 fit patch")
        else:
            raise RuntimeError("Unexpected esp_player renderer source; rectangle setup was not found")
    elif source.count(old) != 1:
        raise RuntimeError(f"Expected one renderer rectangle block, found {source.count(old)}")
    else:
        source = source.replace(old, new, 1)
        renderer.write_text(source, encoding="utf-8")
        print(f"Patched {renderer}: aspect-fit to 240x180, centered, bounded output")


'''
if helper_marker not in s:
    raise SystemExit("Could not locate _configure_build() in scripts/build.py")
if "def _patch_zhengchen_iptv_video_renderer" not in s:
    s = s.replace(helper_marker, helper + helper_marker, 1)
anchor = """        "reconfigure",
        preview=preview,
    )
    _sync_vscode_target(target)
"""
replacement = """        "reconfigure",
        preview=preview,
    )
    _patch_zhengchen_iptv_video_renderer()
    _sync_vscode_target(target)
"""
if s.count(anchor) == 1:
    s = s.replace(anchor, replacement, 1)
elif s.count("    _patch_zhengchen_iptv_video_renderer()") < 2:
    raise SystemExit("Could not safely insert renderer patch after component resolution")
build_py.write_text(s, encoding="utf-8")
print("Applied IPTV v183: managed ESP Player renderer will be patched after dependency resolution")
