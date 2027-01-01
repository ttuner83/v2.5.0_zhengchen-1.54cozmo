#!/usr/bin/env python3
from pathlib import Path
import re, sys

root=Path(sys.argv[1])
p=root/'main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc'
s=p.read_text(encoding='utf-8')

def block_end(src, brace):
    depth=0; i=brace; quote=None; esc=False; line_comment=False; block_comment=False
    while i<len(src):
        c=src[i]; n=src[i+1] if i+1<len(src) else ''
        if line_comment:
            if c=='\n': line_comment=False
        elif block_comment:
            if c=='*' and n=='/': block_comment=False; i+=1
        elif quote:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c==quote: quote=None
        elif c=='/' and n=='/': line_comment=True; i+=1
        elif c=='/' and n=='*': block_comment=True; i+=1
        elif c in ('"', "'"): quote=c
        elif c=='{': depth+=1
        elif c=='}':
            depth-=1
            if depth==0: return i+1
        i+=1
    raise SystemExit('Unbalanced C++ block while removing legacy IPTV code')

def remove_braced_marker(src, marker, suffix=''):
    pos=src.find(marker)
    if pos<0: return src
    start=src.rfind('\n',0,pos)+1
    brace=src.find('{',pos)
    if brace<0: raise SystemExit('Opening brace missing for '+marker)
    end=block_end(src,brace)
    if suffix:
        m=re.match(r'\s*'+re.escape(suffix),src[end:])
        if m: end+=m.end()
    if end<len(src) and src[end]=='\n': end+=1
    return src[:start]+src[end:]

# Remove the complete MCP AddTool call. The first brace after AddTool is
# PropertyList({ ... }), not the lambda body, so parse from the lambda body.
marker='mcp.AddTool("self.iptv.control"'
pos=s.find(marker)
if pos >= 0:
    start=s.rfind('\\n',0,pos)+1
    capture=s.find('[this]',pos)
    if capture < 0: raise SystemExit('IPTV MCP lambda capture not found')
    brace=s.find('{',capture)
    if brace < 0: raise SystemExit('IPTV MCP lambda body not found')
    end=block_end(s,brace)
    tail=re.match(r'\\s*\\);',s[end:])
    if not tail: raise SystemExit('IPTV MCP AddTool terminator not found')
    end += tail.end()
    if end < len(s) and s[end]=='\\n': end+=1
    s=s[:start]+s[end:]
# Remove legacy voice-stop and physical-button IPTV branches.
for marker in ('if (radio->iptv_.IsActive())','if (iptv_.IsActive())'):
    while marker in s: s=remove_braced_marker(s,marker)
# Remove any residual IPTV member calls on standalone lines.
s=re.sub(r'(?m)^\s*(?:radio->)?iptv_\.(?:Stop|PlayFirst|PlayChannelByName)\([^;]*;\s*\n','',s)
# Remove every obsolete handler definition by balanced function body.
for name in ('IptvHandler','IptvPlayHandler','IptvStopHandler','HandleIptv','HandleIptvPlay','HandleIptvStop'):
    marker='ZhengchenWebRadio::'+name+'('
    while marker in s: s=remove_braced_marker(s,marker)
# Remove stale declarations from the header too, including any variants missed by the first pass.
h=root/'main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.h'
hs=h.read_text(encoding='utf-8')
hs=re.sub(r'(?m)^\s*(?:static\s+)?esp_err_t\s+(?:Iptv(?:Play|Stop)?Handler|HandleIptv(?:Play|Stop)?)\s*\([^;]*;\s*\n','',hs)
h.write_text(hs,encoding='utf-8')
p.write_text(s,encoding='utf-8')
remaining=list(re.finditer(r'iptv_|Iptv(?:Handler|PlayHandler|StopHandler)|HandleIptv',s,re.I))
if remaining:
    lines=s.splitlines()
    details=[]
    for m in remaining:
        line=s.count('\\n',0,m.start())+1
        details.append(f"{line}: {lines[line-1].strip()}")
    raise SystemExit('Legacy IPTV references remain in zhengchen_web_radio.cc:\\n'+'\\n'.join(details))
print('Removed remaining IPTV MCP, voice and HTTP handler code from Zhengchen radio source.')
