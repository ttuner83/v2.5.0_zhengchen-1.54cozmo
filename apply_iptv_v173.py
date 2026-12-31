from pathlib import Path
import sys
root=Path(sys.argv[1])
cc=root/'main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.cc'
hh=root/'main/boards/zhengchen/1.54tft-wifi/zhengchen_iptv.h'
wr=root/'main/boards/zhengchen/1.54tft-wifi/zhengchen_web_radio.cc'
s=cc.read_text(); h=hh.read_text(); w=wr.read_text()
def rep(x,a,b,n):
    if x.count(a)!=1: raise SystemExit(f'{n}: expected one match, got {x.count(a)}')
    return x.replace(a,b,1)
h=rep(h,'    bool DeleteChannel(int index);\n    std::string GetChannelsJson() const;','    bool DeleteChannel(int index, const std::string& expected_url = {});\n    int GetChannelCount() const { return static_cast<int>(channels_.size()); }\n    std::string GetChannelsJson() const;','header API')
h=rep(h,'    bool EnsurePlayer();\n    bool StopPlayerAndWait(uint32_t prepare_wait_ms);','    bool EnsurePlayer();\n    bool LoadStoredChannels();\n    bool SaveStoredChannels();\n    bool StopPlayerAndWait(uint32_t prepare_wait_ms);','storage declarations')
h=rep(h,'    std::vector<Channel> channels_;','    std::vector<Channel> channels_;\n    uint32_t storage_generation_ = 0;','storage generation')
hh.write_text(h)
s=rep(s,'#include "esp_crt_bundle.h"\n','#include "esp_crt_bundle.h"\n#include "esp_partition.h"\n#include <utility>\n','partition include')
s=rep(s,'constexpr size_t kMaxChannels = 50;','constexpr size_t kMaxChannels=300;\nconstexpr uint32_t kStoreMagic=0x49505456,kStoreVersion=1;\nconstexpr size_t kStoreSlot=64*1024;\nstruct StoreHeader{uint32_t magic,version,generation,count,length,checksum;};\nuint32_t StoreHash(const uint8_t*p,size_t n){uint32_t h=2166136261u;for(size_t i=0;i<n;++i){h^=p[i];h*=16777619u;}return h;}','channel limit')
s=rep(s,'    g_tv_volume.store(volume_.load());\n}','    g_tv_volume.store(volume_.load());\n    LoadStoredChannels();\n}','constructor restore')
s=rep(s,'    while (pos < text.size() && parsed.size() < kMaxChannels) {','    while (pos < text.size()) {','parse whole playlist')
s=rep(s,'        parsed.push_back({pending_name.empty() ? "Канал " + std::to_string(parsed.size() + 1) : pending_name, url});\n        pending_name.clear();','        parsed.push_back({pending_name.empty() ? "Канал " + std::to_string(parsed.size() + 1) : pending_name, url});\n        if(parsed.size()>kMaxChannels){ESP_LOGE(TAG,"Playlist exceeds 300 channels");return false;}\n        pending_name.clear();','validate max')
s=rep(s,'    if (active_.load()) Stop();\n    channels_.swap(parsed);\n    current_channel_ = -1;\n    ESP_LOGI(TAG, "Loaded %u IPTV channels", static_cast<unsigned>(channels_.size()));\n    return true;','    if(active_.load()){Stop();}\n    std::vector<Channel> old; old.swap(channels_); channels_.swap(parsed); current_channel_=-1;\n    if(!SaveStoredChannels()){channels_.swap(old);ESP_LOGE(TAG,"IPTV save failed; old list restored");return false;}\n    ESP_LOGI(TAG,"Loaded and saved %u IPTV channels",static_cast<unsigned>(channels_.size()));return true;','save playlist')
old="""    if (!IsHttpUrl(clean_url) || clean_url.size() > 700 || channels_.size() >= kMaxChannels) return false;
    channels_.push_back({clean_name.empty() ? "Канал " + std::to_string(channels_.size() + 1) : clean_name.substr(0, 80), clean_url});
    return true;
}

bool ZhengchenIptv::DeleteChannel(int index) {
    if (index < 0 || index >= static_cast<int>(channels_.size())) return false;
    if (active_.load() && current_channel_ == index) { Stop(); current_channel_ = -1; }
    else if (current_channel_ > index) --current_channel_;
    channels_.erase(channels_.begin() + index);
    if (channels_.empty()) current_channel_ = -1;
    return true;
}"""
new="""    if (!IsHttpUrl(clean_url) || clean_url.size() > 700 || channels_.size() >= kMaxChannels) return false;
    channels_.push_back({clean_name.empty() ? "Канал " + std::to_string(channels_.size() + 1) : clean_name.substr(0, 80), clean_url});
    if (!SaveStoredChannels()) { channels_.pop_back(); return false; }
    return true;
}

bool ZhengchenIptv::DeleteChannel(int index, const std::string& expected_url) {
    if (!expected_url.empty() && (index < 0 || index >= static_cast<int>(channels_.size()) || channels_[index].url != expected_url)) {
        index = -1;
        for (size_t i = 0; i < channels_.size(); ++i) {
            if (channels_[i].url == expected_url) { index = static_cast<int>(i); break; }
        }
    }
    if (index < 0 || index >= static_cast<int>(channels_.size())) { return false; }
    const int old_current = current_channel_;
    const Channel removed = channels_[index];
    if (active_.load() && current_channel_ == index) { Stop(); current_channel_ = -1; }
    else if (current_channel_ > index) --current_channel_;
    channels_.erase(channels_.begin() + index);
    if (channels_.empty()) current_channel_ = -1;
    if (!SaveStoredChannels()) {
        channels_.insert(channels_.begin() + index, removed);
        current_channel_ = old_current;
        ESP_LOGE(TAG, "IPTV deletion rolled back: flash write failed");
        return false;
    }
    return true;
}"""
s=rep(s,old,new,'add/delete persistence')
methods="""bool ZhengchenIptv::LoadStoredChannels(){
 const esp_partition_t* part=esp_partition_find_first(ESP_PARTITION_TYPE_DATA,static_cast<esp_partition_subtype_t>(0x40),"iptv_store");
 if(!part||part->size<2*kStoreSlot)return false;
 std::vector<Channel> best;uint32_t bg=0;bool found=false;
 for(size_t slot=0;slot<2;++slot){size_t off=slot*kStoreSlot;StoreHeader hd{};if(esp_partition_read(part,off,&hd,sizeof(hd))!=ESP_OK)continue;
  if(hd.magic!=kStoreMagic||hd.version!=kStoreVersion||hd.count>kMaxChannels||hd.length>kStoreSlot-sizeof(hd))continue;
  std::vector<uint8_t>d(hd.length);if(hd.length&&esp_partition_read(part,off+sizeof(hd),d.data(),hd.length)!=ESP_OK)continue;if(StoreHash(d.data(),d.size())!=hd.checksum)continue;
  std::vector<Channel> tmp;size_t p=0;bool ok=true;
  for(uint32_t i=0;i<hd.count;++i){if(p+4>d.size()){ok=false;break;}uint16_t nl=d[p]|(d[p+1]<<8),ul=d[p+2]|(d[p+3]<<8);p+=4;if(nl>80||!ul||ul>700||p+nl+ul>d.size()){ok=false;break;}
   std::string name(reinterpret_cast<const char*>(d.data()+p),nl);p+=nl;std::string url(reinterpret_cast<const char*>(d.data()+p),ul);p+=ul;if(!IsHttpUrl(url)){ok=false;break;}tmp.push_back({std::move(name),std::move(url)});}
  if(ok&&p==d.size()&&(!found||static_cast<int32_t>(hd.generation-bg)>0)){best.swap(tmp);bg=hd.generation;found=true;}
 }
 if(!found) { return false; }
 channels_.swap(best); storage_generation_=bg; current_channel_=-1;
 ESP_LOGI(TAG,"Restored %u IPTV channels from flash",static_cast<unsigned>(channels_.size())); return true;
}
bool ZhengchenIptv::SaveStoredChannels(){
 const esp_partition_t* part=esp_partition_find_first(ESP_PARTITION_TYPE_DATA,static_cast<esp_partition_subtype_t>(0x40),"iptv_store");if(!part||part->size<2*kStoreSlot)return false;
 std::vector<uint8_t>d;
 for(const auto&c:channels_){if(c.name.size()>80||c.url.empty()||c.url.size()>700)return false;uint16_t n=c.name.size(),u=c.url.size();d.push_back(n);d.push_back(n>>8);d.push_back(u);d.push_back(u>>8);d.insert(d.end(),c.name.begin(),c.name.end());d.insert(d.end(),c.url.begin(),c.url.end());}
 if(d.size()>kStoreSlot-sizeof(StoreHeader)) { return false; }
 uint32_t g=storage_generation_+1; size_t off=(g&1u)*kStoreSlot;
 esp_err_t e=esp_partition_erase_range(part,off,kStoreSlot);if(e!=ESP_OK){ESP_LOGE(TAG,"IPTV erase failed: %s",esp_err_to_name(e));return false;}
 StoreHeader hd{kStoreMagic,kStoreVersion,g,(uint32_t)channels_.size(),(uint32_t)d.size(),StoreHash(d.data(),d.size())};
 e=esp_partition_write(part,off,&hd,sizeof(hd));if(e==ESP_OK&&!d.empty())e=esp_partition_write(part,off+sizeof(hd),d.data(),d.size());
 if(e!=ESP_OK){ESP_LOGE(TAG,"IPTV write failed: %s",esp_err_to_name(e));return false;}storage_generation_=g;ESP_LOGI(TAG,"Saved %u IPTV channels to flash",(unsigned)channels_.size());return true;
}
"""
s=rep(s,'std::string ZhengchenIptv::GetChannelsJson() const {',methods+'\nstd::string ZhengchenIptv::GetChannelsJson() const {','storage functions')
cc.write_text(s)
w=rep(w,'до 50 штук.','до 300 каналов.','UI cap')
w=rep(w,'Можно добавить до 50 каналов. Список хранится до перезагрузки устройства; M3U можно загрузить повторно после запуска.','Можно добавить до 300 каналов. Список сохраняется во флеш-памяти и восстанавливается после перезагрузки.','UI persistence')
w=rep(w,'if(add)add.disabled=(o.channels||[]).length>=50;','if(add)add.disabled=(o.channels||[]).length>=300;','UI add cap')
w=rep(w,'onclick="iptvDeleteChannel(${c.index})"','onclick="iptvDeleteChannel(${c.index},this.dataset.url)" data-url="${esc(c.url)}"','delete URL')
old="async function iptvDeleteChannel(i){if(!confirm('Удалить этот телеканал?'))return;let s=document.getElementById('iptvStatus');try{let r=await fetch('/api/iptv',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'delete',index:i})});let t=await r.text();if(!r.ok)throw Error(t);s.textContent='Канал удалён';iptvRefresh();}catch(e){s.textContent='Ошибка удаления: '+e;}}"
new="async function iptvDeleteChannel(i,u){if(!confirm('Удалить этот телеканал?'))return;let s=document.getElementById('iptvStatus');try{let r=await fetch('/api/iptv',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'delete',index:i,url:u||''})});let t=await r.text();if(!r.ok)throw Error(t);s.textContent='Канал удалён';await iptvRefresh();}catch(e){s.textContent='Ошибка удаления: '+e;}}"
w=rep(w,old,new,'delete JS')
old="async function iptvPlay(i){let r=await fetch('/api/iptv/play?channel='+i);document.getElementById('iptvStatus').textContent=r.ok?'Запускаю телеканал':'Не удалось запустить телеканал';}"
new="async function iptvPlay(i){let s=document.getElementById('iptvStatus');s.textContent='Проверяю канал…';try{let r=await fetch('/api/iptv/play?channel='+i,{cache:'no-store'}),t=await r.text();s.textContent=r.ok?'Плеер запускает канал':('Не удалось запустить: '+t);if(!r.ok)iptvRefresh();}catch(e){s.textContent='Ошибка запуска: '+e;}}"
import re
pattern=r"async function iptvPlay\(i\)\{.*?\}\s*async function iptvStop"
new_fn="async function iptvPlay(i){let s=document.getElementById('iptvStatus');s.textContent='Проверяю канал…';try{let r=await fetch('/api/iptv/play?channel='+i,{cache:'no-store'}),t=await r.text();s.textContent=r.ok?'Плеер запускает канал':('Не удалось запустить: '+t);if(!r.ok)iptvRefresh();}catch(e){s.textContent='Ошибка запуска: '+e;}}"
w,n=re.subn(pattern,new_fn+"\nasync function iptvStop",w,count=1,flags=re.S)
if n!=1: raise SystemExit("play JS function was not found")
w=w.replace("fetch('/api/iptv'),o=await r.json()","fetch('/api/iptv',{cache:'no-store'}),o=await r.json()")
w=w.replace('check URL, playlist, or 50-channel limit','check URL, playlist, flash storage, or 300-channel limit')
w=rep(w,'        const cJSON* index = cJSON_GetObjectItemCaseSensitive(root, "index");\n        ok = cJSON_IsNumber(index) && iptv_.DeleteChannel(index->valueint);','        const cJSON* index = cJSON_GetObjectItemCaseSensitive(root, "index");\n        const cJSON* expected_url = cJSON_GetObjectItemCaseSensitive(root, "url");\n        ok = cJSON_IsNumber(index) && iptv_.DeleteChannel(index->valueint, cJSON_IsString(expected_url) && expected_url->valuestring ? expected_url->valuestring : "");','delete handler')
old='    StopRadio();\n    if (music_player_) music_player_->StopStreaming();\n    if (music_ui_visible_) ShowMusicUi(false);\n    const bool ok = iptv_.PlayChannel(channel);\n    httpd_resp_sendstr(req, ok ? "OK" : "PLAY_FAILED");'
new='    if(channel<0||channel>=iptv_.GetChannelCount()){ESP_LOGE(TAG,"IPTV play rejected: index=%d channels=%d",channel,iptv_.GetChannelCount());httpd_resp_set_status(req,"409 Conflict");httpd_resp_sendstr(req,"NO_SUCH_CHANNEL");return ESP_OK;}\n    StopRadio();\n    if (music_player_) music_player_->StopStreaming();\n    if (music_ui_visible_) ShowMusicUi(false);\n    const bool ok = iptv_.PlayChannel(channel);\n    if(!ok)httpd_resp_set_status(req,"503 Service Unavailable");\n    httpd_resp_sendstr(req, ok ? "OK" : "PLAYER_START_FAILED");'
w=rep(w,old,new,'play handler')
wr.write_text(w)
print('Applied IPTV v173 persistence/list fixes')
