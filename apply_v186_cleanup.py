#!/usr/bin/env python3
from pathlib import Path
import re, sys
r=Path(sys.argv[1]).resolve(); b=r/'main/boards/zhengchen/1.54tft-wifi'
p=b/'zhengchen_web_radio.cc'; s=p.read_text(encoding='utf-8')

def remove_if_block(text, needle):
    start=text.find(needle)
    if start<0: return text
    brace=text.find('{',start)
    if brace<0: raise SystemExit('Malformed IPTV if block')
    depth=0; quote=None; esc=False
    for i in range(brace,len(text)):
        c=text[i]
        if quote:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c==quote: quote=None
            continue
        if c in ('"',"'"): quote=c; continue
        if c=='{': depth+=1
        elif c=='}':
            depth-=1
            if depth==0:
                a=text.rfind('\n',0,start)+1
                z=i+1
                if z<len(text) and text[z]=='\n': z+=1
                return text[:a]+text[z:]
    raise SystemExit('Unclosed IPTV if block')

s=remove_if_block(s,'if (radio->iptv_.IsActive())')
s=remove_if_block(s,'if (iptv_.IsActive())')
# Remove the IPTV MCP tool as one complete registration block.
a=s.find('    mcp.AddTool("self.iptv.control"')
if a>=0:
    z=s.find('    mcp.AddTool("self.radio.control"',a)
    if z<0: raise SystemExit('Radio MCP tool after IPTV tool not found')
    s=s[:a]+s[z:]
# Remove the consecutive IPTV HTTP handler definitions, stopping at the next non-IPTV method.
a=s.find('esp_err_t ZhengchenWebRadio::IptvHandler(')
if a>=0:
    pos=a
    while True:
        m=re.search(r'\nesp_err_t ZhengchenWebRadio::([A-Za-z0-9_]+)\(',s[pos+1:])
        if not m: raise SystemExit('End of IPTV HTTP handlers not found')
        name=m.group(1); nxt=pos+1+m.start()+1
        if 'Iptv' not in name: 
            s=s[:a]+s[nxt:]
            break
        pos=nxt
# Remove the IPTV JavaScript helpers and file input listener.
a=s.find('async function iptvRefresh')
if a>=0:
    z=s.find("document.getElementById('iptvFile').addEventListener",a)
    if z<0: raise SystemExit('IPTV file listener not found')
    z=s.find('\n',z)
    if z<0: z=len(s)
    s=s[:a]+s[z+1:]
# Drop any standalone route declarations/registrations left by earlier formatting variants.
s=re.sub(r'(?m)^.*(?:httpd_uri_t iptv|httpd_register_uri_handler\([^\n]*iptv).*$\n?','',s,flags=re.I)
p.write_text(s,encoding='utf-8')

# Remove residual declarations and ensure the component files are absent.
p=b/'zhengchen_web_radio.h'; s=p.read_text(encoding='utf-8')
s='\n'.join(line for line in s.splitlines() if not re.search(r'iptv|Iptv',line,re.I))+'\n'
p.write_text(s,encoding='utf-8')
for q in [b/'zhengchen_iptv.cc',b/'zhengchen_iptv.h',r/'partitions/v2/16m_zhengchen_iptv.csv']:
    if q.exists(): q.unlink()

# Confirm the intended changes from v186 are present and no IPTV code remains.
checks=[
    (r/'main/features/music/esp32_radio.cc','Esp32Music::ApplyEq(*out_pcm'),
    (b/'zhengchen_web_radio.cc','self.drone_map.display'),
    (b/'zhengchen_web_radio.cc','void ZhengchenWebRadio::ShowDroneMap('),
    (b/'config.json','partitions/v2/16m.csv'),
]
for path,needle in checks:
    if needle not in path.read_text(encoding='utf-8'): raise SystemExit(f'Missing required v186 change: {needle}')
for path in [b/'zhengchen_web_radio.cc',b/'zhengchen_web_radio.h',r/'main/CMakeLists.txt',r/'sdkconfig.defaults.esp32s3',r/'scripts/build.py']:
    hits=[f'{i}:{line}' for i,line in enumerate(path.read_text(encoding='utf-8').splitlines(),1) if re.search(r'iptv|Iptv',line,re.I)]
    if hits: raise SystemExit(f'Remaining IPTV in {path}: '+ '; '.join(hits[:10]))
print('v186 cleanup pass: no IPTV source, handlers, UI or dependencies remain.')
