#!/usr/bin/env python3
"""Patch the resolved managed esp_video_codec component for OpenH264 fallback."""
from pathlib import Path

component = Path("managed_components/espressif__esp_video_codec")
cmake = component / "CMakeLists.txt"
source = component / "src/decoder/esp_video_dec_sw_h264.cpp"
patch_source = Path("iptv_patches/esp_video_dec_sw_h264.cpp")
local_component = Path("components/openh264/CMakeLists.txt")
if not local_component.is_file():
    raise SystemExit("Local OpenH264 component is missing; refusing a Baseline-only IPTV build")
if not cmake.is_file():
    raise SystemExit("Resolved esp_video_codec CMakeLists.txt was not found")
if not patch_source.is_file():
    raise SystemExit("Bundled hybrid H.264 decoder source is missing")
text = cmake.read_text(encoding="utf-8")
old = '''if(CONFIG_VIDEO_DECODER_SW_H264_SUPPORT)
    list(APPEND COMPONENT_SRC "src/decoder/esp_video_dec_sw_h264.c")
endif()
'''
new = '''if(CONFIG_VIDEO_DECODER_SW_H264_SUPPORT)
    list(APPEND COMPONENT_SRC "src/decoder/esp_video_dec_sw_h264.cpp")
    list(APPEND COMPONENT_REQUIRES openh264)
endif()
'''
if old in text:
    text = text.replace(old, new, 1)
elif 'src/decoder/esp_video_dec_sw_h264.cpp' not in text or 'COMPONENT_REQUIRES openh264' not in text:
    raise SystemExit("Unexpected esp_video_codec CMakeLists layout; cannot safely add OpenH264 dependency")
reg_start = text.find("idf_component_register(")
if reg_start < 0:
    raise SystemExit("idf_component_register call not found in esp_video_codec CMakeLists")
reg_end = text.find(")", reg_start)
if reg_end < 0:
    raise SystemExit("idf_component_register closing parenthesis not found")
reg_block = text[reg_start:reg_end]
if "PRIV_REQUIRES" in reg_block:
    priv_pos = reg_block.find("PRIV_REQUIRES")
    line_end = reg_block.find("\n", priv_pos)
    if line_end < 0:
        line_end = len(reg_block)
    if "openh264" not in reg_block[priv_pos:line_end]:
        reg_block = reg_block[:line_end] + " openh264" + reg_block[line_end:]
else:
    reg_block = reg_block.replace("idf_component_register(", "idf_component_register(\n    PRIV_REQUIRES openh264", 1)
text = text[:reg_start] + reg_block + text[reg_end:]
cmake.write_text(text, encoding="utf-8")
source.write_text(patch_source.read_text(encoding="utf-8"), encoding="utf-8")
print("Patched esp_video_codec: TinyH264 retained for Baseline; OpenH264 fallback enabled for Main/High")
