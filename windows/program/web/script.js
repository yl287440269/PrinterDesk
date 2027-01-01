"use strict";
const $=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=v=>v==null||v===""?"—":esc(v);
const date=v=>v?new Date(v).toLocaleString("zh-CN",{hour12:false}):"—";
const num=v=>Number(v).toLocaleString("zh-CN");
const state={page:"overview",devices:[],settings:{interval:60,low:15,timeout:.65,workers:32},job:null,selected:new Set(),filter:"all",search:"",drawerId:null,scanBusy:false,connected:false};
const pages={overview:"运行概览",devices:"打印机列表",discovery:"发现打印机",settings:"系统设置"};
const labels={online:"在线",warning:"告警",offline:"SNMP 无响应",pending:"待采集"};
const counts=()=>{let c={online:0,warning:0,offline:0,pending:0};state.devices.forEach(d=>c[d.status]++);return c};
let toastTimer, detailSeq=0;
function toast(message,error=false){$("toast").textContent=message;$("toast").className="toast"+(error?" error":"");clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").className="toast hidden",4400)}
async function api(path,body){const res=await fetch("/api/"+path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});let data;try{data=await res.json()}catch{throw Error("服务响应异常")}if(!res.ok)throw Error(data.error||"请求失败");return data}
function pill(s){return '<span class="pill '+esc(s)+'">'+esc(labels[s]||s)+'</span>'}
function pageTitle(name,subtitle,actions=""){return '<div class="page-head"><div><h1>'+name+'</h1><p>'+subtitle+'</p></div><div class="actions">'+actions+'</div></div>'}
function empty(title,desc,button=""){return '<div class="empty"><div><div class="empty-symbol">▤</div><h3>'+title+'</h3><p>'+desc+'</p>'+button+'</div></div>'}
function metric(title,val,sub,ico,cls=""){return '<div class="metric"><div class="metric-top">'+title+'<span class="metric-icon '+cls+'">'+ico+'</span></div><strong>'+num(val)+'</strong><small>'+sub+'</small></div>'}
function deviceTable(devices){
 if(!devices.length)return empty(state.devices.length?"没有匹配的打印机":"还没有添加打印机",state.devices.length?"更改搜索关键词或状态筛选。":"扫描所在局域网的指定网段，发现并添加支持 SNMP 的打印机。",state.devices.length?"":'<button class="button primary" data-page="discovery">＋ 发现打印机</button>');
 return '<div class="table-wrap"><table><thead><tr><th>打印机 / 型号</th><th>IP 地址</th><th>状态</th><th>最低耗材余量</th><th>主要计数器</th><th>最后采集</th><th>操作</th></tr></thead><tbody>'+devices.map(d=>{
 const levels=(d.supplies||[]).filter(s=>s.percent!=null).map(s=>s.percent);
 const min=levels.length?Math.min(...levels):null;const counter=(d.counters||[]).find(c=>c.unit_code===7||c.unit_code===8)||(d.counters||[])[0];
 return '<tr><td><div class="device-cell"><span class="printer-glyph" aria-hidden="true"></span><div><button class="link-text" data-detail="'+d.id+'"><strong>'+fmt(d.name)+'</strong></button><small title="'+esc(d.model||"")+'">'+fmt(d.model)+'</small></div></div></td><td class="mono">'+esc(d.ip)+(d.port!==161?":"+d.port:"")+'</td><td>'+pill(d.status)+'<div class="muted">'+(d.polling?"采集中…":d.status==="online"?esc(d.busy):"")+'</div></td><td>'+(min==null?"—":'<div class="no-wrap">'+min+'%</div><meter class="meter '+(min<=state.settings.low?"low":"")+'" min="0" max="100" value="'+min+'">'+min+'%</meter>')+'</td><td>'+(counter?num(counter.value)+' <span class="muted">'+esc(counter.unit)+'</span>':"—")+'</td><td class="muted">'+date(d.checked)+'</td><td><button class="button small" data-detail="'+d.id+'">详情</button></td></tr>'
 }).join("")+'</tbody></table></div><div class="device-count">显示 '+devices.length+' 台打印机</div>';
}
function renderOverview(){
 const c=counts();const alerts=state.devices.filter(d=>["warning","offline"].includes(d.status));
 const total=state.devices.length;const online=c.online+c.warning;
 return pageTitle("运行概览","集中查看局域网打印机的在线情况、告警和耗材状态。")+
 '<div class="metric-grid">'+metric("已管理设备",total,"已添加到设备清单","▤")+metric("在线设备",online,total?Math.round(online/total*100)+"% 的设备有 SNMP 响应":"等待首次采集","✓","green")+metric("需要关注",c.warning,"设备异常或耗材不足","!","amber")+metric("无响应",c.offline,"连接或 SNMP 访问异常","×","red")+'</div>'+
 '<div class="overview-grid"><section class="panel summary-panel"><div class="panel-head"><h2>设备状态</h2><button class="button link" data-page="devices">全部设备 ›</button></div><div class="panel-body"><p class="summary-line">在线率 <strong>'+(total?Math.round(online/total*100)+"%":"—")+'</strong></p><progress class="progress" value="'+online+'" max="'+Math.max(1,total)+'"></progress><div class="divider"></div><div class="status-list">'+Object.keys(labels).map(s=>'<div><i class="status-dot '+s+'"></i>'+labels[s]+'<strong>'+c[s]+'</strong></div>').join("")+'</div></div></section>'+
 '<section class="panel summary-panel"><div class="panel-head"><h2>当前告警</h2><span class="muted">'+alerts.length+' 台设备</span></div><div class="panel-body">'+(alerts.length?alerts.slice(0,4).map(d=>'<div class="alert-row"><span class="alert-icon '+(d.status==="offline"?"offline":"")+'">!</span><div class="device-name"><strong>'+esc(d.name)+'</strong><small>'+esc(d.alerts.join("；"))+'</small></div><button class="button small" data-detail="'+d.id+'">查看</button></div>').join(""):'<div class="empty-mini">暂无活跃告警<br><span class="muted">设备完成 SNMP 采集后，异常将在此显示。</span></div>')+'</div></section></div>'+
 '<section class="panel"><div class="panel-head"><h2>设备列表</h2><div class="actions"><button class="button small" data-action="manual">＋ 手动添加</button><button class="button link" data-page="devices">查看全部 ›</button></div></div>'+deviceTable(state.devices.slice(0,6))+'</section>';
}
function renderDevices(){
 return pageTitle("打印机列表","查看设备、管理连接配置并导出设备清单。",'<button class="button" data-action="export">↓ 导出 CSV</button><button class="button primary" data-action="manual">＋ 手动添加</button>')+
 '<section class="panel"><div class="toolbar"><div class="search-group"><input class="input" id="search" placeholder="搜索名称、IP、型号…" value="'+esc(state.search)+'"><select id="filter"><option value="all">全部状态</option>'+Object.entries(labels).map(([k,v])=>'<option value="'+k+'" '+(state.filter===k?"selected":"")+'>'+v+'</option>').join("")+'</select></div><span class="result-count">共 '+state.devices.length+' 台设备</span></div><div id="device-results">'+deviceTable(filtered())+'</div></section>';
}
function filtered(){const q=state.search.toLowerCase().trim();return state.devices.filter(d=>(state.filter==="all"||d.status===state.filter)&&(!q||[d.name,d.ip,d.model,d.serial,d.device_location].some(v=>String(v||"").toLowerCase().includes(q))))}
function versionSelect(selected="2c",auto=true){return '<select name="version">'+(auto?'<option value="auto" '+(selected==="auto"?"selected":"")+'>自动（v2c → v1）</option>':"")+'<option value="2c" '+(selected==="2c"?"selected":"")+'>SNMP v2c</option><option value="1" '+(selected==="1"?"selected":"")+'>SNMP v1</option></select>'}
function renderDiscovery(){
 return pageTitle("发现打印机","扫描指定 IPv4 网段，将识别到的打印机批量加入管理。",'<button class="button" data-action="manual">＋ 手动添加</button>')+
 '<div class="scan-layout"><section class="panel"><div class="panel-head"><h2>扫描设置</h2><span class="muted">UDP / SNMP</span></div><form id="scan-form" class="panel-body"><div class="form-grid"><div class="field wide"><label for="subnet">IPv4 网段（CIDR）</label><input class="input" name="subnet" id="subnet" required placeholder="例如：192.168.1.0/24" value="'+esc(state.job?.subnet||"")+'"><small>仅扫描您有权限管理的内网，单次最多 4096 个地址。</small></div><div class="field"><label>SNMP 版本</label>'+versionSelect("auto")+'</div><div class="field"><label>UDP 端口</label><input class="input" type="number" name="port" value="161" min="1" max="65535" required></div><div class="field"><label>SNMP 只读团体名</label><input class="input" type="password" name="community" value="public" required maxlength="128" autocomplete="off"><small>与打印机 SNMP 设置保持一致。</small></div><div class="field"><label>每个请求的超时（秒）</label><input class="input" type="number" min="0.15" max="3" step="0.05" name="timeout" value="'+state.settings.timeout+'" required></div></div><div class="form-footer"><span class="muted">使用标准打印机 MIB 判定设备类型<br>扫描结果不会自动加入设备清单。</span><button class="button primary" id="scan-submit" type="submit">开始扫描</button></div></form></section>'+
 '<section class="panel"><div class="panel-head"><h2>扫描前确认</h2></div><div class="panel-body"><ul class="note-list"><li><span class="bullet">✓</span>运行本工具的电脑能访问所选打印机网段。</li><li><span class="bullet">✓</span>打印机已启用 SNMP v1 或 v2c，并开放相应 UDP 端口。</li><li><span class="bullet">✓</span>输入正确的只读团体名，避免使用写权限。</li></ul><div class="divider"></div><p class="muted">跨网段扫描需要路由和防火墙允许 SNMP 流量。</p></div></section></div><div id="scan-result"></div>';
}
function drawScan(){
 const box=$("scan-result");if(!box)return;
 const j=state.job;const submit=$("scan-submit");
 submit.disabled=state.scanBusy||j?.state==="running";submit.textContent=j?.state==="running"?"扫描中…":state.scanBusy?"正在启动…":"开始扫描";
 if(!j){box.innerHTML='<section class="panel"><div class="panel-head"><h2>扫描结果</h2></div>'+empty("等待扫描","输入目标网段后点击开始扫描，结果会实时出现在此处。")+'</section>';return}
 const pct=j.total?Math.round(j.done/j.total*100):0;
 const available=j.results.filter(r=>!r.added);state.selected=new Set([...state.selected].filter(ip=>available.some(r=>r.ip===ip)));
 const sel=state.selected.size;
 box.innerHTML='<section class="panel"><div class="panel-head"><h2>扫描结果</h2><span class="muted">'+esc(j.subnet)+'</span></div><div class="panel-body"><div class="scan-status"><div class="scan-status-top"><strong>'+({running:j.cancelling?"正在取消…":"正在扫描",finished:"扫描完成",cancelled:"扫描已取消",error:"扫描失败"}[j.state]||"")+' · '+pct+'%</strong>'+(j.state==="running"?'<button class="button small" data-action="cancel-scan" '+(j.cancelling?"disabled":"")+'>停止扫描</button>':'<span class="muted">'+date(j.finished)+'</span>')+'</div><progress class="progress" value="'+j.done+'" max="'+Math.max(1,j.total)+'"></progress><p>已检查 '+j.done+' / '+j.total+' 个地址 · 发现 '+j.results.length+' 台打印机</p></div>'+
 (j.results.length?'<div class="toolbar"><label class="check-row"><input id="select-all" type="checkbox" '+(available.length&&sel===available.length?"checked":"")+' '+(!available.length?"disabled":"")+'> 全选未添加设备（'+available.length+'）</label><button class="button primary" data-action="add-selected" '+(!sel?"disabled":"")+'>添加所选 '+sel+' 台</button></div><div class="table-wrap"><table><thead><tr><th>选择</th><th>名称 / 型号</th><th>IP 地址</th><th>SNMP</th><th>识别依据</th><th>操作</th></tr></thead><tbody>'+j.results.map(r=>'<tr><td><input type="checkbox" data-select-ip="'+esc(r.ip)+'" '+(state.selected.has(r.ip)?"checked":"")+' '+(r.added?"disabled":"")+' aria-label="选择 '+esc(r.ip)+'"></td><td><div class="device-cell"><span class="printer-glyph"></span><div><strong>'+esc(r.name)+'</strong><small title="'+esc(r.model)+'">'+esc(r.model)+'</small></div></div></td><td class="mono">'+esc(r.ip)+'</td><td>v'+esc(r.version)+'</td><td class="muted">'+esc(r.evidence)+'</td><td>'+(r.added?'<span class="pill online">已添加</span>':'<button class="button small" data-add-ip="'+esc(r.ip)+'">＋ 添加</button>')+'</td></tr>').join("")+'</tbody></table></div>':empty(j.state==="running"?"正在查找打印机":"未发现打印机",j.state==="running"?"发现的设备将持续显示在这里。":"请检查网段、SNMP 设置、团体名和网络连通性，也可以尝试手动添加。"))+'</div></section>';
}
function renderSettings(){
 const s=state.settings;
 return pageTitle("系统设置","调整后台采集频率、告警阈值和扫描参数。")+
 '<section class="panel settings-panel"><div class="panel-head"><h2>监控与扫描</h2></div><form id="settings-form" class="panel-body"><div class="form-grid"><div class="field"><label>自动采集间隔（秒）</label><input class="input" name="interval" type="number" min="0" max="3600" value="'+s.interval+'" required><small>0 表示关闭自动采集；否则为 30–3600 秒。</small></div><div class="field"><label>耗材告警阈值（%）</label><input class="input" name="low" type="number" min="1" max="50" value="'+s.low+'" required><small>余量或废粉盒剩余空间低于或等于该值时告警。</small></div><div class="field"><label>默认 SNMP 超时（秒）</label><input class="input" name="timeout" type="number" step=".05" min=".15" max="3" value="'+s.timeout+'" required></div><div class="field"><label>扫描并发数</label><input class="input" name="workers" type="number" min="1" max="64" value="'+s.workers+'" required><small>较高并发可加快扫描，默认 32。</small></div></div><div class="form-footer"><button type="submit" class="button primary">保存设置</button></div></form></section>'+
 '<section class="panel settings-panel"><div class="panel-head"><h2>本地数据与访问安全</h2></div><div class="panel-body"><div class="detail-grid"><div class="detail-item"><small>运行位置</small><strong>本地电脑 · 127.0.0.1</strong></div><div class="detail-item"><small>管理方式</small><strong>SNMP v1 / v2c，只读</strong></div><div class="detail-item"><small>数据存储</small><strong>SQLite · 本机用户数据目录</strong></div><div class="detail-item"><small>采集历史</small><strong>最近 200 条 / 每台设备</strong></div></div><div class="divider"></div><div class="notice">SNMP v1/v2c 团体名不加密。仅在可信内网使用只读团体名；数据库保存在本地，请勿对外共享。当前版本不执行 SNMP SET、不向打印机发送打印任务。</div><div class="form-footer"><span class="muted">退出后停止自动采集，已保存数据不会删除。</span><button class="button danger" data-action="shutdown">退出 PrinterDesk</button></div></div></section>';
}
function renderPage(){
 $("breadcrumb").textContent=pages[state.page];document.querySelectorAll(".nav-item").forEach(b=>b.classList.toggle("active",b.dataset.page===state.page));
 $("content").innerHTML=({overview:renderOverview,devices:renderDevices,discovery:renderDiscovery,settings:renderSettings}[state.page])();
 if(state.page==="discovery")drawScan();
}
function go(page){
 if(!pages[page])return;
 state.page=page;if(location.hash!=="#"+page)history.replaceState(null,"","#"+page);
 renderPage();window.scrollTo({top:0,behavior:"instant"});
}
function updateDevices(){
 $("nav-count").textContent=state.devices.length;
 if(state.page==="overview")$("content").innerHTML=renderOverview();
 if(state.page==="devices"){const list=$("device-results");if(list){list.innerHTML=deviceTable(filtered());const count=document.querySelector(".result-count");if(count)count.textContent="共 "+state.devices.length+" 台设备"}}
}
let loading=false;
async function loadDevices(silent=true){
 if(loading)return;loading=true;
 try{state.devices=await api("devices");state.connected=true;$("connection-text").textContent="本地服务已连接";document.querySelector(".local-card .dot").className="dot live";
 $("last-refresh").textContent="界面更新 "+new Date().toLocaleTimeString("zh-CN",{hour12:false});updateDevices();if(state.drawerId&&!$("modal-backdrop").classList.contains("hidden"))return;if(state.drawerId)openDetail(state.drawerId,true)
 }catch(e){state.connected=false;$("connection-text").textContent="本地服务连接失败";document.querySelector(".local-card .dot").className="dot dead";$("last-refresh").textContent="服务连接失败";if(!silent)toast(e.message,true)}finally{loading=false}
}
let scanLoading=false;
async function loadScan(){
 if(scanLoading)return;scanLoading=true;
 try{state.job=await api("scan/current");if(state.page==="discovery")drawScan()}catch(e){if(state.page==="discovery"&&state.job?.state==="running")toast(e.message,true)}finally{scanLoading=false}
}
async function addSelected(ips){
 if(!state.job||!ips.length)return;
 try{const r=await api("scan/"+state.job.id+"/add",{ips});toast(r.added?"已添加 "+r.added+" 台打印机，正在采集":"设备已在清单中");state.selected.clear();await loadScan();await loadDevices()}catch(e){toast(e.message,true)}
}
function dItem(label,val){return '<div class="detail-item"><small>'+label+'</small><strong>'+fmt(val)+'</strong></div>'}
function renderDetail(d){
 let counter=d.counters||[],supplies=d.supplies||[];
 return '<div class="drawer-header"><div><h2>'+esc(d.name)+'</h2><p>'+esc(d.model||"型号未知")+'</p></div><button class="close" data-action="close-drawer" aria-label="关闭">×</button></div><div class="drawer-content"><div class="inline-status">'+pill(d.status)+'<span class="muted">'+(d.polling?"正在采集…":d.status==="online"?esc(d.busy):"")+'</span><span class="muted">最近采集：'+date(d.checked)+'</span></div><div class="actions"><button class="button primary small" data-poll="'+d.id+'">↻ 立即采集</button><button class="button small" data-edit="'+d.id+'">编辑配置</button><button class="button small danger" data-remove="'+d.id+'">移除</button><a class="button small" href="http://'+esc(d.ip)+'" target="_blank" rel="noopener noreferrer">设备网页 ↗</a></div>'+
 (d.status==="offline"?'<div class="error-box">'+esc(d.error)+'。'+(d.seen?"以下型号、耗材和计数器为最后成功采集的数据，并非实时状态。":"")+'</div>':d.alerts?.length?'<div class="notice">'+esc(d.alerts.join("；"))+'</div>':"")+
 '<div class="drawer-section"><h3>设备信息</h3><div class="detail-grid">'+dItem("IP 地址",d.ip)+dItem("SNMP 版本 / 端口","v"+d.version+" / "+d.port)+dItem("序列号",d.serial)+dItem("位置",d.device_location)+dItem("最后成功采集",date(d.seen))+dItem("系统运行时间",d.uptime!=null?Math.floor(d.uptime/100/3600)+" 小时":"—")+'</div></div>'+
 '<div class="drawer-section"><h3>打印计数器</h3>'+(counter.length?'<div class="counter-list">'+counter.map(c=>'<div class="counter"><strong>'+num(c.value)+'</strong><small>'+esc(c.unit)+' · 累计 ('+esc(c.index)+')</small></div>').join("")+'</div>':'<p class="muted">设备未提供可读取的计数器数据。</p>')+'</div>'+
 '<div class="drawer-section"><h3>耗材与维护件</h3>'+(supplies.length?supplies.map(s=>'<div class="supply"><div class="supply-title"><span>'+esc(s.name)+(s.class===4?' <span class="muted">剩余空间</span>':'')+'</span><span>'+ (s.percent!=null?s.percent+"%":s.level===-3?"有余量":"未知")+'</span></div>'+(s.percent!=null?'<meter class="meter '+(s.percent<=state.settings.low?"low":"")+'" min="0" max="100" value="'+s.percent+'"></meter>':'<span class="muted">设备未报告可换算的百分比</span>')+'</div>').join(""):'<p class="muted">设备未提供可读取的耗材数据。</p>')+'</div>'+
 '<div class="drawer-section"><h3>近期采集记录</h3>'+(d.history?.length?d.history.slice(0,12).map(h=>'<div class="history"><span>'+pill(h.reachable?"online":"offline")+'</span><span>'+esc(date(h.ts))+'</span><span class="muted">'+(h.counters?.[0]?num(h.counters[0].value)+" "+esc(h.counters[0].unit):h.reachable?"已采集":"无响应")+'</span></div>').join(""):'<p class="muted">暂无采集历史。</p>')+'</div></div>';
}
async function openDetail(id,quiet=false){
 const seq=++detailSeq;
 state.drawerId=id;$("drawer").classList.remove("hidden");$("drawer-backdrop").classList.remove("hidden");
 if(!quiet)$("drawer").innerHTML='<div class="drawer-header"><h2>正在读取设备…</h2><button class="close" data-action="close-drawer">×</button></div>';
 try{const d=await api("devices/"+id);if(seq!==detailSeq||state.drawerId!==id)return;const scroll=$("drawer").scrollTop;$("drawer").innerHTML=renderDetail(d);if(quiet)$("drawer").scrollTop=scroll}catch(e){if(!quiet){toast(e.message,true);closeDrawer()}}
}
function closeDrawer(){detailSeq++;state.drawerId=null;$("drawer").classList.add("hidden");$("drawer-backdrop").classList.add("hidden")}
function showModal(html){$("modal").innerHTML=html;$("modal-backdrop").classList.remove("hidden")}
function closeModal(){$("modal-backdrop").classList.add("hidden");$("modal").innerHTML=""}
function modalHead(title){return '<div class="modal-header"><h2>'+title+'</h2><button class="close" data-action="close-modal" aria-label="关闭">×</button></div>'}
function manual(){
 showModal(modalHead("手动添加打印机")+'<form id="manual-form" class="modal-body"><div class="form-grid"><div class="field wide"><label>打印机 IP 地址</label><input class="input" name="ip" placeholder="192.168.1.100" required></div><div class="field"><label>SNMP 版本</label>'+versionSelect("2c")+'</div><div class="field"><label>UDP 端口</label><input class="input" type="number" name="port" min="1" max="65535" value="161" required></div><div class="field wide"><label>只读团体名</label><input class="input" name="community" type="password" value="public" maxlength="128" required autocomplete="off"></div><div class="field"><label>本地名称（可选）</label><input class="input" maxlength="120" name="alias" placeholder="例如：前台打印机"></div><div class="field"><label>安装位置（可选）</label><input class="input" maxlength="120" name="location" placeholder="例如：一楼"></div><label class="check-row wide"><input name="allow_unverified" type="checkbox"> 即使 SNMP 暂时不可达，也加入清单</label></div><div class="form-footer"><button class="button" type="button" data-action="close-modal">取消</button><button class="button primary" type="submit">验证并添加</button></div></form>');
}
async function edit(id){
 try{const d=await api("devices/"+id);showModal(modalHead("编辑打印机配置")+'<form id="edit-form" data-id="'+id+'" class="modal-body"><div class="form-grid"><div class="field wide"><label>IP 地址</label><input class="input" value="'+esc(d.ip)+'" disabled></div><div class="field"><label>本地名称</label><input class="input" name="alias" maxlength="120" value="'+esc(d.alias)+'" placeholder="使用设备报告的名称"></div><div class="field"><label>安装位置</label><input class="input" name="location" maxlength="120" value="'+esc(d.location)+'"></div><div class="field"><label>SNMP 版本</label>'+versionSelect(d.version,false)+'</div><div class="field"><label>UDP 端口</label><input class="input" type="number" name="port" min="1" max="65535" value="'+d.port+'" required></div><div class="field wide"><label>新的只读团体名（留空保持原值）</label><input class="input" type="password" name="community" maxlength="128" autocomplete="off"></div></div><div class="form-footer"><button class="button" type="button" data-action="close-modal">取消</button><button class="button primary" type="submit">保存配置</button></div></form>')}catch(e){toast(e.message,true)}
}
document.addEventListener("click",async e=>{
 const b=e.target.closest("button, a.brand");if(!b)return;
 if(b.matches("a.brand")){e.preventDefault();go("overview");return}
 if(b.dataset.page){go(b.dataset.page);return}
 if(b.dataset.detail){openDetail(b.dataset.detail);return}
 if(b.dataset.addIp){await addSelected([b.dataset.addIp]);return}
 if(b.dataset.edit){edit(b.dataset.edit);return}
 if(b.dataset.poll){try{const r=await api("devices/"+b.dataset.poll+"/poll",{});toast(r.queued?"已启动 SNMP 采集":"设备正在采集中");await loadDevices()}catch(e){toast(e.message,true)}return}
 if(b.dataset.remove){if(confirm("移除该打印机及其本地采集历史？不会修改打印机本身。")){try{await api("devices/"+b.dataset.remove+"/remove",{});closeDrawer();toast("打印机已移除");await loadDevices();await loadScan()}catch(e){toast(e.message,true)}}return}
 if(b.id==="refresh-all"){try{const r=await api("devices/poll-all",{});toast("已启动 "+r.queued+" 台设备的采集");await loadDevices()}catch(e){toast(e.message,true)}return}
 switch(b.dataset.action){
 case "manual":manual();break;
 case "shutdown":
  if(confirm("退出 PrinterDesk 并停止后台扫描与采集？")){try{await api("shutdown",{});toast("程序正在退出，您可以关闭此页面。");setTimeout(()=>{$("connection-text").textContent="本地程序已退出";$("last-refresh").textContent="程序已退出"},300)}catch(e){toast(e.message,true)}}break;
 case "close-modal":closeModal();break;
 case "close-drawer":closeDrawer();break;
 case "export":location.href="/api/export";break;
 case "cancel-scan":try{await api("scan/"+state.job.id+"/cancel",{});await loadScan()}catch(e){toast(e.message,true)}break;
 case "add-selected":await addSelected([...state.selected]);break;
 }
});
$("drawer-backdrop").addEventListener("click",closeDrawer);
$("modal-backdrop").addEventListener("click",e=>{if(e.target===$("modal-backdrop"))closeModal()});
document.addEventListener("keydown",e=>{if(e.key==="Escape"){if(!$("modal-backdrop").classList.contains("hidden"))closeModal();else closeDrawer()}});
document.addEventListener("input",e=>{if(e.target.id==="search"){state.search=e.target.value;$("device-results").innerHTML=deviceTable(filtered())}});
document.addEventListener("change",e=>{
 if(e.target.id==="filter"){state.filter=e.target.value;$("device-results").innerHTML=deviceTable(filtered())}
 if(e.target.id==="select-all"){state.selected=new Set(e.target.checked?state.job.results.filter(r=>!r.added).map(r=>r.ip):[]);drawScan()}
 if(e.target.dataset.selectIp){if(e.target.checked)state.selected.add(e.target.dataset.selectIp);else state.selected.delete(e.target.dataset.selectIp);drawScan()}
});
document.addEventListener("submit",async e=>{
 const f=e.target;if(!["scan-form","settings-form","manual-form","edit-form"].includes(f.id))return;e.preventDefault();
 const body=Object.fromEntries(new FormData(f).entries());const btn=f.querySelector('button[type="submit"]');btn.disabled=true;
 try{
 if(f.id==="scan-form"){state.scanBusy=true;state.selected.clear();const r=await api("scan",body);state.job=await api("scan/"+r.id);toast("开始扫描目标网段");drawScan()}
 if(f.id==="settings-form"){state.settings=await api("settings",body);toast("设置已保存");await loadDevices();renderPage()}
 if(f.id==="manual-form"){body.allow_unverified=f.elements.allow_unverified.checked;btn.textContent="正在验证…";const r=await api("devices/manual",body);closeModal();toast(r.added?"打印机已添加":"该设备已存在");await loadDevices();go("devices");openDetail(r.id)}
 if(f.id==="edit-form"){if(!body.community)delete body.community;await api("devices/"+f.dataset.id+"/edit",body);closeModal();toast("配置已保存");await loadDevices();openDetail(f.dataset.id,true)}
 }catch(e){toast(e.message,true)}finally{state.scanBusy=false;btn.disabled=false;if(f.id==="scan-form")drawScan();if(f.id==="manual-form")btn.textContent="验证并添加"}
});
(async()=>{
 try{state.settings=await api("settings")}catch(e){toast("无法读取本地服务："+e.message,true)}
 const initial=location.hash.slice(1);go(pages[initial]?initial:"overview");
 await loadDevices(false);await loadScan();
 setInterval(()=>loadDevices(),4000);setInterval(()=>{if(state.page==="discovery"||state.job?.state==="running")loadScan()},1000);
})();
