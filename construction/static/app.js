"use strict";
const app = document.querySelector("#app");
const dialog = document.querySelector("#dialog");
const modalForm = document.querySelector("#modal-form");
const content = document.querySelector("#modal-content");
let documentView = null;
let state, section = "overview", selectedRequest = null, selectedShipment = null, selectedIssue = null, search = "", onlyShort = false, stockLocation = null, modalSubmit, busy = false;
let requestListFilter = "all";
const role = () => state.user.role;
const allowed = (...roles) => roles.includes(role());
const warehouse = () => allowed("admin","warehouse_manager","warehouse_worker");
const manualReceipt = () => allowed("admin","warehouse_worker");
const catalog = () => allowed("admin","warehouse_manager");
const manager = () => allowed("warehouse_manager");
const buyer = () => allowed("procurement");
const reportsVisible = () => !allowed("warehouse_manager","procurement");
const requester = () => catalog()||allowed("project_manager","engineer");
const purchaser = () => allowed("admin","procurement");
const supplyVisible = () => warehouse()||purchaser()||allowed("director");
const material = id => state.materials.find(m=>m.id===Number(id));
const locationName = id => state.locations.find(l=>l.id===Number(id))?.name || "—";
const balance = (mid,lid) => state.stocks.find(s=>s.material_id===mid && s.location_id===lid)?.quantity || 0;
const incoming = (mid,lid) => (state.shipments||[]).filter(s=>s.destination_id===lid).reduce((sum,s)=>sum+s.lines.filter(l=>l.material_id===mid).reduce((q,l)=>q+l.quantity-l.received,0),0);
const projects = () => state.locations.filter(l=>l.kind==="project");
const materialsFor = lid => {
  const ids=new Set((state.project_materials||[]).filter(s=>s.project_id===Number(lid)).map(s=>s.material_id));
  return state.materials.filter(m=>ids.has(m.id));
};
const stockedMaterials = lid => {
  lid=Number(lid);
  const ids=new Set(state.stocks.filter(s=>s.location_id===lid&&s.quantity>0).map(s=>s.material_id));
  for(const v of state.movements)if(v.source_id===lid||(v.destination_id===lid&&(v.kind==="receipt"||!v.shipment_id)))ids.add(v.material_id);
  return state.materials.filter(m=>ids.has(m.id));
};
const contractorVisible = () => catalog()||allowed("director");
const issueCode = id => "PT-"+String(id).padStart(5,"0");
const issueStatus = i => i.lines.every(l=>l.returned===l.quantity)?["Tam qaytarılıb","green"]:i.lines.some(l=>l.returned>0)?["Qismən qaytarılıb","amber"]:["Təhvil verilib","blue"];
const selectedProject = () => projects().some(p=>p.id===stockLocation)?stockLocation:projects().length===1?projects()[0].id:"";
const locationLabel = l => l.kind==="central"?"Köhnə qalıq (bölüşdürülməmiş)":l.name;
const ensureProjects = () => {if(projects().length)return true;toast(allowed("admin")?"Əvvəl layihə yaradın.":"Layihəni Super Admin yaratmalıdır.");return false;};
const n = v => new Intl.NumberFormat("az-AZ",{maximumFractionDigits:3}).format(v/1000);
const money = v => v==null?"—":new Intl.NumberFormat("az-AZ",{minimumFractionDigits:2,maximumFractionDigits:2}).format(v/100)+" ₼";
const batchCode = id => "TG-"+String(id).padStart(5,"0");
const openRequest = r => r.mode==="project"&&["approved","partial"].includes(r.status);
const toOrder = l => l.procurement?.to_order??Math.max(0,l.quantity-(l.ready||0));
const requestOrders = r => (state.purchase_orders||[]).filter(o=>o.request_id===r.id);
const date = v => v ? new Date(v).toLocaleString("az-AZ",{timeZone:"Asia/Baku",dateStyle:"short",timeStyle:"short"}) : "—";
const code = id => "TL-"+String(id).padStart(5,"0");
const esc = v => String(v ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const iconPaths = {
 box:'<path d="m3 7 9-5 9 5-9 5-9-5Zm0 0v10l9 5 9-5V7M12 12v10"/>',
 home:'<path d="m3 10 9-7 9 7v10h-6v-6H9v6H3z"/>',
 building:'<path d="M4 21V3h12v18M16 9h4v12M2 21h20M8 7h4M8 11h4M8 15h4"/>',
 list:'<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h6M9 11h6M9 15h6"/>',
 transfer:'<path d="M3 7h17m-4-4 4 4-4 4M21 17H4m4-4-4 4 4 4"/>',
 chart:'<path d="M3 21h18M5 18v-7h4v7M11 18V6h4v12M17 18V3h4v15"/>',
 users:'<circle cx="9" cy="7" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3M17 4a3 3 0 0 1 0 6m1 4a5 5 0 0 1 3 5v2"/>',
 logout:'<path d="M11 3H4v18h7M9 12h12m-4-4 4 4-4 4"/>',
 check:'<path d="m4 13 5 5L20 6"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
 cross:'<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/>',
 plus:'<path d="M12 4v16M4 12h16"/>',
 upload:'<path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/>',
 download:'<path d="M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5"/>',
 search:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
 alert:'<path d="m12 3 10 18H2zM12 9v5m0 3v1"/>',
 arrow:'<path d="M3 12h17m-6-6 6 6-6 6"/>',
 back:'<path d="M21 12H4m6-6-6 6 6 6"/>',
 menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',
 close:'<path d="m5 5 14 14m0-14L5 19"/>',
 };
const icon = name => '<span class="icon" aria-hidden="true"><svg viewBox="0 0 24 24">'+(iconPaths[name]||iconPaths.box)+'</svg></span>';
const button = (text,action,symbol="",type="") => '<button class="btn '+type+'" data-action="'+action+'" type="button">'+(symbol?icon(symbol):"")+esc(text)+'</button>';
const badge = (text,color="") => '<span class="badge '+color+'">'+esc(text)+'</span>';
const stat = (label,value,symbol,color="") => '<div class="stat '+color+'"><div class="stat-icon">'+icon(symbol)+'</div><div><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div></div>';
const stats = (...items) => '<div class="stats">'+items.join("")+'</div>';
const title = (name,subtitle="",actions="") => '<div class="page-head"><div><h1>'+esc(name)+'</h1><p class="sub">'+esc(subtitle)+'</p></div><div class="actions">'+actions+'</div></div>';
const card = (head,body,foot="") => '<section class="card">'+(head?'<div class="card-head">'+head+'</div>':"")+body+foot+'</section>';
const empty = text => '<div class="empty">'+esc(text)+'</div>';
const table = (headers,rows) => rows.length?'<div class="table-wrap"><table><thead><tr>'+headers.map(h=>'<th'+(h.startsWith("#")?' class="num"':'')+'>'+esc(h.replace(/^#/,""))+'</th>').join("")+'</tr></thead><tbody>'+rows.join("")+'</tbody></table></div>':empty("Göstəriləcək məlumat yoxdur.");
const cell = (text,cls="") => '<td'+(cls?' class="'+cls+'"':"")+'>'+text+'</td>';
const row = (cells,cls="") => '<tr class="'+cls+'">'+cells.join("")+'</tr>';
const numeric = (v,cls="") => cell(esc(n(v)),"num "+cls);
const searchable = (str) => String(str).toLocaleLowerCase("az");
const matches = (...strings) => !search||searchable(strings.join(" ")).includes(searchable(search));
const searchBox = () => '<label class="search">'+icon("search")+'<input data-search aria-label="Axtar" placeholder="Axtar" value="'+esc(search)+'"></label>';
const requestStatus = s => ({pending:["Anbara göndərilib","blue"],approved:["Anbara göndərilib","blue"],partial:["Qismən göndərilib","amber"],completed:["Tamamlanıb","green"],rejected:["Bağlanıb","red"]})[s]||[s,""];
const requestDisplay = r => {
  if(r.mode==="project"){
    if(r.status==="completed")return ["Tamamlanıb","green"];
    if(r.status==="rejected")return ["Bağlanıb","red"];
    if(r.lines.every(l=>l.ready>=l.quantity))return ["Hazır","green"];
    const waiting=r.lines.some(l=>toOrder(l)>0);
    const sent=r.lines.some(l=>l.procurement?.sent>0);
    const transit=r.lines.some(l=>l.procurement?.in_transit>0);
    const ordered=r.lines.some(l=>l.procurement?.ordered>0||l.procurement?.allocated>0);
    if(sent&&waiting)return ["Qismən göndərilib","amber"];
    if(transit)return ["Yoldadır","blue"];
    if(ordered)return ["Təminat gözləyir","blue"];
    return [sent?"Qalan tələb açıqdır":buyer()?"Yeni tələb":"Təchizat gözləyir","amber"];
  }
  return r.status==="partial"&&r.lines.every(l=>l.delivered===l.quantity)?["Qəbul gözləyir","blue"]:requestStatus(r.status);
};
const statusBadge = r => badge(...requestDisplay(r));
const shipmentCode = id => "TT-"+String(id).padStart(5,"0");
const shipmentStatus = s => ({in_transit:["Yoldadır","blue"],partial:["Qismən qəbul","amber"],completed:["Tam qəbul edilib","green"]})[s]||[s,""];
const canReceive = sh => sh.status!=="completed"&&(catalog()||(sh.destination_kind==="central"?warehouse():allowed("engineer","project_manager")&&state.user.project_id===sh.destination_id));
const purchaseCode = id => "TS-"+String(id).padStart(5,"0");
const purchaseStatus = s => ({ordered:["Sifariş edilib","blue"],partial:["Qismən qəbul edilib","amber"],completed:["Tam qəbul edilib","green"],cancelled:["Ləğv edilib","red"]})[s]||[s,""];
const orderStatus = o => o.status==="ordered"&&o.dispatched_at?["Yoldadır","blue"]:purchaseStatus(o.status);
const todayBaku = () => {
  const parts=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Baku",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date()).map(p=>[p.type,p.value]));
  return parts.year+"-"+parts.month+"-"+parts.day;
};
const isLate = o => isOpenPurchase(o)&&o.expected_date&&o.expected_date<todayBaku();
const canReceivePurchase = o => isOpenPurchase(o)&&warehouse()&&(o.unit_price==null||!!o.dispatched_at);
const moveNames={receipt:"Mədaxil",dispatch:"Layihəyə çıxış",transfer:"Transfer",consumption:"İstifadə"};
const moveLabel = m => m.contractor_issue_id?(m.kind==="receipt"?"Podratçıdan qaytarılma":"Podratçıya təhvil"):m.kind==="receipt"&&m.shipment_id?"Təhvil-qəbul":moveNames[m.kind]||m.kind;
const moveSource = m => m.source||m.contractor_name||(m.shipment_id?"Yolda":"Təchizatçı");
const moveDestination = m => m.destination||m.contractor_name||"İstifadə";
function stockStatus(m,quantity) {
  if(quantity===0) return ["Bitib","red"];
  if(quantity<=m.minimum) return ["Az qalıb","amber"];
  return ["Normal","green"];
}
async function api(path,body) {
  const headers={"Content-Type":"application/json"};
  if(state?.user?.csrf)headers["X-CSRF-Token"]=state.user.csrf;
  const response=await fetch(path,{method:body===undefined?"GET":"POST",headers,...(body===undefined?{}:{body:JSON.stringify(body)})});
  const data=await response.json();
  if(!response.ok) {const err=new Error(data.error||"Xəta baş verdi.");err.status=response.status;throw err;}
  return data;
}
async function reload() {
  const initial=!state;
  state=await api("/api/state");
  if(initial) {
    section=buyer()?"overview":manager()&&!(state.project_materials||[]).length?"materials":role()==="engineer"||role()==="warehouse_worker"?"requests":"overview";
    selectedRequest=null;selectedShipment=null;selectedIssue=null;search="";onlyShort=false;requestListFilter="all";stockLocation=projects()[0]?.id??null;
  }
  render();
}
function toast(message) {const el=document.querySelector("#toast");el.className="toast";el.textContent=message;clearTimeout(toast.timer);toast.timer=setTimeout(()=>el.textContent="",3500);}
function login(message="") {
  state=null;
  if(dialog.open)dialog.close();
  app.innerHTML='<div class="login"><section class="login-box"><div class="brand">'+icon("box")+' Anbar</div><h1>Sistemə giriş</h1><p class="sub">Tikinti layihələri və materialların idarə edilməsi</p><form id="login-form" class="form-grid"><label class="field">İstifadəçi adı<input name="username" required autocomplete="username"></label><label class="field">Şifrə<input type="password" name="password" required autocomplete="current-password"></label><div class="error" id="login-error">'+esc(message)+'</div><button class="btn primary" type="submit">Daxil ol '+icon("arrow")+'</button></form></section></div>';
  document.querySelector("#login-form").addEventListener("submit",async e=>{
    e.preventDefault();const form=e.currentTarget;form.querySelector("button").disabled=true;
    try {await api("/api/login",Object.fromEntries(new FormData(form)));section="overview";await reload();}
    catch(err){document.querySelector("#login-error").textContent=err.message;form.querySelector("button").disabled=false;}
  });
}
const nav=[
 ["overview","İcmal","home"],["materials","Material kataloqu","box"],["stock","Layihə qalıqları","box"],["projects","Layihələr","building"],
 ["requests","Tələbnamələr","list"],["shipments","Transferlər","transfer"],["contractors","Podratçılar","users"],["supply","Təchizat","box"],["movements","Material hərəkətləri","transfer"],["reports","Hesabatlar","chart"],["users","İstifadəçilər","users"]
];
const managerNav = [
 ["overview","İcmal","home"],["materials","Materiallar","box"],["projects","Layihələr","building"],
 ["requests","Tələbnamələr","list"],["supply","Satınalmalar","box"],["contractors","Podratçılar","users"]
];
const managerGroups = {
  projects:[["projects","Layihələr"],["stock","Qalıqlar"],["shipments","Transferlər"],["movements","Hərəkətlər"]],
  supply:[["supply","Satınalmalar"],["purchase-report","Satınalma hesabatı"]]
};
const buyerNav = [["overview","İcmal","home"],["requests","Tələbnamələr","list"],["supply","Satınalmalar","box"],["projects","Layihələr","building"]];
const buyerGroups = {projects:[["projects","Layihələr"],["stock","Qalıqlar"],["materials","Materiallar"]]};
const navGroups = () => manager()?managerGroups:buyer()?buyerGroups:{};
const navParent = name => name==="document"?navParent(documentView?.backSection||"requests"):name==="purchase-report"?"supply":Object.keys(navGroups()).find(group=>navGroups()[group].some(([key])=>key===name))||name;
const visibleNav = () => manager()?managerNav:buyer()?buyerNav:nav.filter(x=>(x[0]!=="users"||allowed("admin"))&&(x[0]!=="supply"||supplyVisible())&&(x[0]!=="contractors"||contractorVisible())&&(x[0]!=="reports"||reportsVisible()));
function sectionNav() {
  const group=navGroups()[navParent(section)];
  if(!group)return "";
  return '<nav class="section-nav" aria-label="Bölmələr">'+group.map(([key,label])=>'<button type="button" class="'+(section===key?"active":"")+'" data-section="'+key+'"'+(section===key?' aria-current="page"':"")+'>'+esc(label)+'</button>').join("")+'</nav>';
}
function render() {
  if(!state)return;
  if(section==="reports"&&!reportsVisible())section="overview";
  const parent=navParent(section),active=visibleNav().find(k=>k[0]===parent)||visibleNav()[0];
  const child=section==="document"?"Sənəd":section==="purchase-report"?"Satınalma hesabatı":parent!==section?navGroups()[parent]?.find(([key])=>key===section)?.[1]:"";
  const req=state.requests.find(r=>r.id===selectedRequest);
  const initials=state.user.name.split(/\s+/).slice(0,2).map(x=>x[0]).join("").toUpperCase();
  app.innerHTML='<div class="shell"><aside class="sidebar" id="sidebar"><div class="brand">'+icon("box")+' Anbar</div><nav class="nav">'+visibleNav().map(([key,name,symbol])=>'<button class="'+(key===parent?"active":"")+'" data-section="'+key+'"'+(key===parent?' aria-current="page"':"")+'>'+icon(symbol)+esc(name)+'</button>').join("")+'</nav><div class="sidebar-foot"><nav class="nav"><button data-action="logout">'+icon("logout")+' Çıxış</button></nav></div></aside><main class="main"><header class="topbar"><div class="crumb"><button class="btn small mobile" data-action="menu" aria-label="Menyu">'+icon("menu")+'</button><span>'+esc(active[1])+'</span>'+(child?'<span>/</span><span>'+esc(child)+'</span>':"")+(section==="requests"&&req?'<span>/</span><b>'+code(req.id)+'</b>':"")+'</div><div class="profile">'+button("Yenilə","refresh","","small")+'<div class="avatar">'+esc(initials)+'</div><div class="profile-name"><strong>'+esc(state.user.name)+'</strong><span class="role">'+esc(state.roles[role()])+'</span></div></div></header><div class="page" id="page">'+pageHtml()+'</div></main></div>';
}
function go(name,itemId=null) {
  if(name==="requests"&&itemId===null&&section!=="requests")requestListFilter="all";
  section=name;selectedRequest=name==="requests"?itemId:null;selectedShipment=name==="shipments"?itemId:null;selectedIssue=name==="contractors"?itemId:null;search="";onlyShort=false;render();
}
function pageHtml() {return sectionNav()+sectionHtml();}
function sectionHtml() {
  if(section==="materials")return materialsPage();
  if(section==="stock")return stockPage();
  if(section==="contractors"&&contractorVisible())return selectedIssue?contractorDetail():contractorsPage();
  if(section==="projects")return projectsPage();
  if(section==="requests")return selectedRequest ? requestDetail() : requestsPage();
  if(section==="shipments")return selectedShipment ? shipmentDetail() : shipmentsPage();
  if(section==="supply"&&supplyVisible())return manager()?expectedGoodsPage():supplyPage();
  if(section==="purchase-report"&&supplyVisible())return purchaseReportPage();
  if(section==="document"&&supplyVisible())return documentPage();
  if(section==="movements")return movementsPage();
  if(section==="reports"&&reportsVisible())return reportsPage();
  if(section==="users"&&allowed("admin"))return usersPage();
  return buyer()?buyerOverview():overviewPage();
}
function buyerOverview(){
  const active=state.requests.filter(openRequest);
  const needs=active.filter(r=>r.lines.some(l=>toOrder(l)>0));
  const orders=state.purchase_orders||[],open=orders.filter(isOpenPurchase);
  return title("İcmal","Layihələrdən gələn tələblər və satınalmalar",button("Tələbnamələrə bax","show.requests","arrow","primary"))+
    stats(stat("Alınmalı tələbnamə",needs.length,"list","amber"),stat("Sifarişdə",open.filter(o=>!o.dispatched_at).length,"clock"),stat("Yoldadır",open.filter(o=>o.dispatched_at).length,"transfer"),stat("Gecikən sifarişlər",open.filter(isLate).length,"alert","red"))+
    card('<h2>Alınmalı materialları olan tələbnamələr</h2>',requestsTable(needs))+
    card('<h2>Gözlənilən satınalmalar</h2>'+button("Hamısına bax","show.expected","arrow","small"),purchaseTable(open.slice(0,10)));
}
function overviewPage() {
  const items=projects().flatMap(p=>stockedMaterials(p.id).map(m=>({p,m,q:balance(m.id,p.id)})));
  const low=items.filter(x=>x.q>0&&x.q<=x.m.minimum);
  const out=items.filter(x=>x.q===0);
  const pending=state.requests.filter(r=>["approved","partial"].includes(r.status));
  const expected=(state.purchase_orders||[]).filter(isOpenPurchase);
  return title("İcmal","Tikinti layihələrinin material vəziyyəti",requester()?button("Yeni tələbnamə","request.add","plus","primary"):"")+
    stats(stat("Material çeşidi",state.materials.length,"box"),stat("Aktiv layihələr",projects().length,"building","green"),stat("Az qalanlar",low.length,"clock","amber"),stat("Stokda yoxdur",out.length,"cross","red"))+
    card('<h2>Diqqət tələb edən materiallar</h2>'+button("Qalıqlara bax","show.stock","arrow","small"),
      table(["Layihə","Material","#Qalıq","#Minimum qalıq həddi","Vəziyyət"],[...out,...low].map(({p,m,q})=>{
        const [name,color]=stockStatus(m,q);
        return row([cell(esc(p.name)),cell('<strong>'+esc(m.name)+'</strong><small>'+esc(m.code)+'</small>'),cell(esc(n(q)+" "+m.unit),"num"),numeric(m.minimum),cell(badge(name,color))],"row-"+color);
      })))+
    card('<h2>Son tələbnamələr</h2>'+button("Hamısı ("+pending.length+" gözləyir)","show.requests","arrow","small"),requestsTable(state.requests.slice(0,8)))+
    (manager()?card('<h2>Gözlənilən mallar ('+expected.length+')</h2>'+button("Hamısına bax","show.expected","arrow","small"),purchaseTable(expected.slice(0,8),{readOnly:true})):"")+
    card('<h2>Qəbul gözləyən transferlər</h2>'+button("Təhvil-təslim","show.shipments","arrow","small"),shipmentsTable((state.shipments||[]).filter(s=>s.status!=="completed").slice(0,8)))+
    card('<h2>Son material hərəkətləri</h2>',movementTable(state.movements.slice(0,6)));
}
function stockTable(items,lid,compact=false) {
  return table(["Material","Kateqoriya","#Qalıq",...(!compact?["#Yolda (gələn)"]:[]),"#Minimum qalıq həddi","Vəziyyət",...(catalog()&&!compact?[""]:[])],items.map(m=>{
    const q=balance(m.id,lid),[name,color]=stockStatus(m,q);
    return row([cell('<strong>'+esc(m.name)+'</strong><small>SKU: '+esc(m.code)+'</small>'),cell(esc(m.category||"—")),cell('<strong>'+esc(n(q))+' '+esc(m.unit)+'</strong>',"num"),...(!compact?[numeric(incoming(m.id,lid))]:[]),numeric(m.minimum),cell(badge(name,color)),...(catalog()&&!compact?[cell(button("Hədd","material.minimum:"+m.id,"","small"))]:[])],"row-"+color);
  }));
}
function projectFilter(options){
  return '<select class="select-filter" id="stock-location" aria-label="Layihə seç">'+options.map(l=>'<option value="'+l.id+'" '+(stockLocation===l.id?"selected":"")+'>'+esc(locationLabel(l))+'</option>').join("")+'</select>';
}
function planProgress(m){
  const plan=m.planned_quantity;
  if(plan==null)return '<span class="tag">Plan qeyd edilməyib</span>';
  if(plan===0)return '<strong class="plan-value">0</strong>';
  const used=m.used_quantity||0,stock=m.stock_quantity||0;
  let remaining=plan;
  const segments=[["used",used],["stock",stock],["missing",m.to_bring||0]].map(([kind,value])=>{
    const part=Math.min(remaining,Math.max(0,value)),offset=(plan-remaining)/plan*100;remaining-=part;
    return part?'<rect class="plan-segment '+kind+'" x="'+offset+'" width="'+(part/plan*100)+'" y="0" height="8"/>':"";
  }).join("");
  const percent=(used/plan*100).toLocaleString("az-AZ",{maximumFractionDigits:1});
  return '<strong class="plan-value">'+esc(n(plan))+'</strong><svg class="plan-track" viewBox="0 0 100 8" preserveAspectRatio="none" role="img" aria-label="'+esc(percent+'% istifadə olunub')+'">'+segments+'</svg><small>'+esc(percent)+'% istifadə</small>';
}
const optionalQuantity = value => value==null?"—":esc(n(value));
function materialsPage() {
  if(!projects().some(p=>p.id===stockLocation))stockLocation=projects()[0]?.id??null;
  const current=projects().find(l=>l.id===stockLocation);
  const actions=catalog()?(projects().length?
    button("Excel yüklə","import","upload","outline")+button("Material əlavə et","material.add","plus","primary")+
    (state.materials.length?button("Mövcud material","material.assign","box","outline"):""):
    (allowed("admin")?button("Layihə yarat","project.add","plus","primary"):"")):"";
  if(!current)return title("Material kataloqu","Layihələr üzrə istifadə ediləcək materiallar",actions)+card("",empty(allowed("admin")?"Əvvəl layihə yaradın.":"Super Admin layihəni yaratdıqdan sonra material əlavə edə bilərsiniz."));
  const items=materialsFor(current.id),list=items.filter(m=>matches(m.name,m.code,m.category));
  const membership=new Map((state.project_materials||[]).filter(p=>p.project_id===current.id).map(p=>[p.material_id,p]));
  return title("Material kataloqu",current.name,actions)+
    card(projectFilter(projects())+'<span class="tag">'+items.length+' material</span>'+searchBox(),
      '<div class="catalog-progress-table">'+table(["Material","Kateqoriya","Vahid","#Planlaşdırılan miqdar","#Daxil olub","#İstifadə olunub","#O cümlədən podratçıya təhvil","#Faktiki qalıq","#Layihəyə gətirilməsi qalan","#İstifadəsi qalan","#Minimum qalıq həddi",...(catalog()?["Əməliyyat"]:[])],list.map(m=>{
        const p=membership.get(m.id)||{},q=balance(m.id,current.id);
        return row([
          cell('<strong>'+esc(m.name)+'</strong><small>'+esc(m.code)+'</small>'),cell(esc(m.category||"—")),cell(esc(m.unit)),cell(planProgress({...p,stock_quantity:q}),"num"),
          numeric(p.received_quantity||0),numeric(p.used_quantity||0),numeric(p.contractor_quantity||0),cell('<strong class="'+(q>0?'plan-stock-value':'')+'">'+esc(n(q))+'</strong>',"num"),
          cell(optionalQuantity(p.to_bring),"num "+(p.to_bring>0?"short":"")),cell(optionalQuantity(p.remaining_use),"num"),numeric(m.minimum),
          ...(catalog()?[cell('<div class="catalog-edit-actions">'+button("Plan","material.plan:"+current.id+","+m.id,"","small")+button("Hədd","material.minimum:"+m.id,"","small")+'</div>')]:[])
        ]);
      }))+'</div>','<div class="card-body catalog-progress-foot"><div class="plan-legend"><span><i class="used"></i>İstifadə olunub</span><span><i class="stock"></i>Faktiki qalıq</span><span><i class="missing"></i>Gətirilməsi qalan</span></div><div class="notice">Planlaşdırılan miqdar faktiki qalıq yaratmır. Gətirilməsi qalan = plan − istifadə − faktiki qalıq (yolda olanlar da daxil). Podratçıya təhvil avtomatik istifadəyə daxil edilir; geri qaytarılan miqdar istifadəni azaldır və qalığı artırır. '+(manager()?"Faktiki gələn malları Tələbnamələr → Gözlənilən mallar bölməsindən qəbul edin.":"Faktiki qalıq yalnız material qəbulu və ya mədaxil zamanı artır.")+'</div></div>');
}
function stockPage() {
  if(!state.locations.some(l=>l.id===stockLocation))stockLocation=projects()[0]?.id??state.locations[0]?.id??null;
  const current=state.locations.find(l=>l.id===stockLocation);
  if(!current)return title("Layihə qalıqları","Faktiki qəbul edilmiş materiallar",allowed("admin")?button("Layihə yarat","project.add","plus","primary"):"")+card("",empty(allowed("admin")?"Əvvəl layihə yaradın.":"Layihəni Super Admin yaratmalıdır."));
  const legacy=current.kind==="central",items=stockedMaterials(current.id),list=items.filter(m=>matches(m.name,m.code,m.category));
  const zero=items.filter(m=>balance(m.id,current.id)===0).length;
  const low=items.filter(m=>{const q=balance(m.id,current.id);return q>0&&q<=m.minimum;}).length;
  const actions=warehouse()?(legacy?button("Layihəyə transfer","transfer","transfer","primary"):
    (manualReceipt()?button("Mədaxil","receipt","plus","primary"):"")+button("Transfer","transfer","transfer","outline")+
    (catalog()?button("Podratçıya təhvil","contractor.issue","arrow","outline"):"")):"";
  return title("Layihə qalıqları",locationLabel(current),actions)+
    (legacy?card("",'<div class="card-body"><div class="notice">Əvvəlki sistemdən qalan materialdır. Yalnız layihəyə transfer edilə bilər.</div></div>'):"")+
    stats(stat("Faktiki stokda",items.length-zero,"box"),stat("Normal",items.length-zero-low,"check","green"),stat("Az qalıb",low,"clock","amber"),stat("Tükənib",zero,"cross","red"))+
    card(projectFilter(state.locations)+searchBox(),stockTable(list,current.id));
}
function projectsPage() {
  const cards=projects().map(p=>{
    const materials=stockedMaterials(p.id).filter(m=>balance(m.id,p.id)>0).length;
    const requests=state.requests.filter(r=>r.project_id===p.id&&!["completed","rejected"].includes(r.status)).length;
    return '<article class="project"><div class="project-top"><div class="stat-icon">'+icon("building")+'</div><div><h2>'+esc(p.name)+'</h2><div class="meta">'+esc(p.address||"Tikinti layihəsi")+'</div></div></div><div class="grid-two"><div><div class="meta">Material çeşidi</div><strong>'+materials+'</strong></div><div><div class="meta">Açıq tələbnamə</div><strong>'+requests+'</strong></div></div>'+button("Material qalığı","project.stock:"+p.id,"box","outline")+button("Kataloq","project.catalog:"+p.id,"box","small")+'</article>';
  });
  return title("Layihələr","Hər tikinti sahəsinin ayrıca material qalığı",allowed("admin")?button("Layihə yarat","project.add","plus","primary"):"")+(cards.length?'<div class="project-grid">'+cards.join("")+'</div>':card("",empty("Hələ layihə yaradılmayıb.")));
}
function requestsTable(requests) {
  const supply=supplyVisible();
  return table(["Tələbnamə","Layihə","Yaradan","#Material çeşidi",...(supply?["#Alınmalı çeşid","#Yolda çeşid"]:[]),"Status","Tarix"],requests.map(r=>row([
    cell('<button class="table-link" data-action="request.open:'+r.id+'">'+code(r.id)+'</button>'),cell(esc(r.project_name)),cell(esc(r.creator)),cell(esc(r.lines.length),"num"),
    ...(supply?[cell(String(openRequest(r)?r.lines.filter(l=>toOrder(l)>0).length:0),"num"),cell(String(r.lines.filter(l=>l.procurement?.in_transit>0).length),"num")]:[]),cell(statusBadge(r)),cell(esc(date(r.created_at)))
  ])));
}
const requestListFilters = [["all","Hamısı","list",""],["completed","Tamamlanıb","check","green"],["ready","Hazır","check","green"],["waiting","Gözləyir","clock","amber"]];
function requestListStatus(r){
  if(r.status==="completed")return "completed";
  if(r.status==="rejected")return "closed";
  return requestDisplay(r)[0]==="Hazır"?"ready":"waiting";
}
function requestFilterCard(key,label,count,symbol,color){
  const active=requestListFilter===key;
  return '<button type="button" class="stat request-filter '+color+(active?' active':'')+'" data-action="request.filter:'+key+'" aria-pressed="'+active+'"><span class="stat-icon">'+icon(symbol)+'</span><span><span>'+esc(label)+'</span><strong>'+esc(count)+'</strong></span></button>';
}
function requestsPage() {
  const groups={all:[],completed:[],ready:[],waiting:[],closed:[]};
  for(const r of state.requests){groups.all.push(r);groups[requestListStatus(r)].push(r);}
  const shown=groups[requestListFilter].filter(r=>matches(code(r.id),r.project_name,r.creator,requestDisplay(r)[0]));
  return title("Tələbnamələr","Layihələr üzrə material ehtiyacı və faktiki qalıq",requester()?button("Yeni tələbnamə","request.add","plus","primary"):"")+
    stats(...requestListFilters.map(([key,label,symbol,color])=>requestFilterCard(key,label,groups[key].length,symbol,color)))+
    card('<h2>Tələbnamələr'+(requestListFilter!=="all"?' · '+esc(requestListFilters.find(([key])=>key===requestListFilter)[1]):'')+'</h2>'+searchBox(),shown.length?requestsTable(shown):empty(search?"Axtarışa uyğun tələbnamə yoxdur.":"Bu status üzrə tələbnamə yoxdur."));
}
function readiness(req) {
  return req.lines.map(l=>{
    const m=material(l.material_id),stock=balance(l.material_id,req.project_id),ready=l.ready??0,short=l.quantity-ready;
    const color=short===0?"green":ready>0?"amber":"red";
    return {...l,m,stock,ready,short,color,status:short===0?"Hazır":ready>0?"Qismən hazır":"Çatışmır"};
  });
}
function requestDetail() {
  const req=state.requests.find(r=>r.id===selectedRequest);
  if(!req)return empty("Tələbnamə tapılmadı.");
  const action=button("Geri","show.requests","back");
  const info=card('<h2>Tələbnamə məlumatı</h2>'+statusBadge(req),'<div class="card-body grid-two"><div><p class="tag">Yaradan · '+esc(date(req.created_at))+'</p><strong>'+esc(req.creator)+'</strong></div><div><p class="tag">Qeyd</p>'+esc(req.note||"—")+'</div></div>');
  if(req.mode!=="project"){
    const canConvert=catalog()&&["approved","partial"].includes(req.status)&&req.lines.some(l=>l.delivered<l.quantity);
    return title("Köhnə tələbnamə",code(req.id)+" · "+req.project_name,action+(canConvert?button("Qalan ehtiyacı keçir","request.convert:"+req.id,"arrow","primary"):""))+
      card('<h2>Əvvəlki sistemin qeydi</h2>',table(["Material","#Tələb","#Göndərilib","#Qəbul edilib","#Yolda"],req.lines.map(l=>row([cell(esc(material(l.material_id)?.name)),numeric(l.quantity),numeric(l.delivered),numeric(l.received),numeric(l.delivered-l.received)])))+(req.review_note?'<div class="card-body">'+esc(req.review_note)+'</div>':""))+
      card('<h2>Göndərişlər və qəbullar</h2>',shipmentsTable((state.shipments||[]).filter(s=>s.request_id===req.id)))+info;
  }
  const data=readiness(req),ready=data.filter(l=>l.color==="green"),partial=data.filter(l=>l.color==="amber"),out=data.filter(l=>l.color==="red");
  const withSupply=supplyVisible(),canSupply=purchaser()&&openRequest(req)&&data.some(l=>toOrder(l)>0);
  const orders=requestOrders(req);
  const shown=data.filter(l=>(!onlyShort||l.short>0)&&matches(l.m.name,l.m.code));
  const totalShort=data.filter(l=>l.short>0).length;
  const canComplete=requester()&&["approved","partial"].includes(req.status)&&totalShort===0;
  const rows=shown.map(l=>row([
    cell('<strong>'+esc(l.m.name)+'</strong><small>SKU: '+esc(l.m.code)+' · '+esc(l.m.unit)+'</small>'),numeric(l.quantity),numeric(l.stock),
    cell(esc(n(l.ready))+(l.issued?'<small>Podratçı: '+esc(n(l.issued))+'</small>':""),"num"),
    ...(withSupply?[numeric(l.procurement?.ordered||0),numeric(l.procurement?.sent||0),numeric(l.procurement?.in_transit||0),numeric(l.procurement?.received||0),
      numeric(openRequest(req)?toOrder(l):0,openRequest(req)&&toOrder(l)>0?"short":"")]:[]),
    l.short?numeric(l.short,"short"):cell("—","num"),cell(badge(l.status,l.color))
  ],"row-"+l.color));
  const summary='<div class="summary"><div class="warning '+(totalShort?"":"good")+'">'+icon(totalShort?"alert":"check")+esc(totalShort?totalShort+" material çeşidi çatışmır":"Çatışmayan material yoxdur")+'</div>'+(canComplete?button("Tələbnaməni tamamla","request.complete:"+req.id,"check","primary"):'<span class="tag">'+esc(requestDisplay(req)[0])+'</span>')+'</div>';
  return title("Tələbnamənin yoxlanması",req.project_name+" · "+code(req.id),action+
    (withSupply?button("Excel","request.excel:"+req.id,"download","outline")+button("Çap et / PDF","document.request:"+req.id,"list","outline"):"")+
    (canSupply?button("Material seç və göndər","request.supply:"+req.id,"check","primary"):"")+
    (catalog()&&req.status!=="rejected"&&data.some(l=>l.stock>0&&l.quantity>(l.issued||0))?button("Podratçıya təhvil","contractor.issue.request:"+req.id,"arrow","outline"):""))+
   (withSupply?stats(stat("Material çeşidi",data.length,"box"),stat("Alınmalı çeşid",openRequest(req)?data.filter(l=>toOrder(l)>0).length:0,"alert","red"),stat("Yolda çeşid",data.filter(l=>l.procurement?.in_transit>0).length,"transfer","amber"),stat("Tam hazır",ready.length,"check","green")):
    stats(stat("Material çeşidi",data.length,"box"),stat("Tam hazır",ready.length,"check","green"),stat("Qismən hazır",partial.length,"clock","amber"),stat("Çatışmır",out.length,"cross","red")))+
   card('<div class="tabs"><button class="tab '+(!onlyShort?"active":"")+'" data-action="filter.all">Hamısı ('+data.length+')</button><button class="tab '+(onlyShort?"active":"")+'" data-action="filter.short">Çatışmayanlar ('+totalShort+')</button></div>'+searchBox(),
     table(["Material","#Tələb","#Layihə qalığı","#Təmin olunub",...(withSupply?["#Sifarişdə","#Cəmi göndərilib","#Yolda","#Qəbul edilib","#Alınmalıdır"]:[]),"#Tələbdən qalan","Status"],rows),summary)+
   (withSupply?card('<h2>Təchizatçının cavabları və göndərişlər</h2>',orders.length?requestPurchaseHistory(orders):empty("Hələ bu tələbnaməyə bağlı satınalma və ya göndəriş yoxdur."),
    '<div class="card-body"><div class="notice">Göndərilən miqdar faktiki qalıq deyil. “Alınmalıdır” hesabında layihənin mövcud qalığı, açıq sifarişlər və transferlər nəzərə alınır.</div></div>'):"")+info;
}
function shipmentsTable(items) {
  return table(["Göndəriş","Haradan","Haraya","Material çeşidi","Göndərən","Status","Tarix"],items.map(sh=>row([
    cell('<button class="table-link" data-action="shipment.open:'+sh.id+'">'+shipmentCode(sh.id)+'</button><small>'+esc(sh.request_id?code(sh.request_id):"Transfer")+'</small>'),
    cell(esc(sh.source)),cell(esc(sh.destination)),
    cell(sh.lines.filter(l=>l.received===l.quantity).length+" / "+sh.lines.length),
    cell(esc(sh.dispatcher)),cell(badge(...shipmentStatus(sh.status))+(sh.reported?'<small>'+badge("Fərq bildirilib","red")+'</small>':"")),cell(esc(date(sh.dispatched_at)))
  ])));
}
function shipmentsPage() {
  const ships=state.shipments||[];
  return title("Təhvil-təslim","Göndərilən, yolda olan və faktiki qəbul edilmiş materiallar")+
    stats(stat("Göndərişlər",ships.length,"list"),stat("Tam qəbul",ships.filter(s=>s.status==="completed").length,"check","green"),stat("Yolda / qismən",ships.filter(s=>s.status!=="completed").length,"transfer","amber"),stat("Fərq bildirilib",ships.filter(s=>s.reported).length,"alert","red"))+
    card('<h2>Göndərişlər</h2>'+searchBox(),shipmentsTable(ships.filter(s=>matches(shipmentCode(s.id),s.source,s.destination,s.dispatcher,s.request_id?code(s.request_id):"",shipmentStatus(s.status)[0],...s.lines.map(l=>l.material_name)))));
}
function shipmentDetail() {
  const sh=(state.shipments||[]).find(s=>s.id===selectedShipment);
  if(!sh)return empty("Göndəriş tapılmadı.");
  const pending=sh.lines.filter(l=>l.received<l.quantity);
  const action=button("Geri","show.shipments","back")+(canReceive(sh)?button("Fərq bildir","shipment.report:"+sh.id,"alert","danger")+button("Qəbul et","shipment.receive:"+sh.id,"check","primary"):"");
  const rows=sh.lines.map(l=>row([
    cell('<strong>'+esc(l.material_name)+'</strong><small>SKU: '+esc(l.code)+' · '+esc(l.unit)+'</small>'),numeric(l.quantity),numeric(l.received),numeric(l.quantity-l.received),
    cell(badge(...shipmentStatus(l.received===l.quantity?"completed":l.received?"partial":"in_transit")))
  ],l.received===l.quantity?"row-green":l.received?"row-amber":"row-blue"));
  return title("Təhvil-təslim · "+shipmentCode(sh.id),sh.source+" → "+sh.destination,action)+
    stats(stat("Material çeşidi",sh.lines.length,"box"),stat("Tam qəbul",sh.lines.length-pending.length,"check","green"),stat("Qəbul gözləyir",pending.length,"clock","amber"),stat("Fərq qeydləri",sh.events.filter(e=>e.kind==="discrepancy").length,"alert","red"))+
    card('<h2>Göndərilən materiallar</h2>'+badge(...shipmentStatus(sh.status)),table(["Material","#Göndərilib","#Qəbul edilib","#Yolda","Status"],rows))+
    card('<h2>Göndəriş məlumatı</h2>','<div class="card-body grid-two"><div><p class="tag">Göndərən · '+esc(date(sh.dispatched_at))+'</p><strong>'+esc(sh.dispatcher)+'</strong></div><div><p class="tag">Sənəd</p>'+esc(sh.reference||"—")+'</div><div><p class="tag">Qeyd</p>'+esc(sh.note||"—")+'</div></div>')+
    card('<h2>Qəbul və fərq tarixçəsi</h2>',table(["Əməliyyat","Məsul şəxs","Miqdar","Qeyd","Tarix"],sh.events.map(e=>row([cell(badge(e.kind==="receipt"?"Qəbul":"Fərq bildirildi",e.kind==="receipt"?"green":"red")),cell(esc(e.actor)),cell((e.details||[]).map(d=>{const m=material(d.material_id);return esc((m?.name||"Material")+" · "+n(d.quantity)+" "+(m?.unit||""));}).join("<br>")||"—"),cell(esc(e.note||"—")),cell(esc(date(e.created_at)))]))));
}
const isOpenPurchase = o => ["ordered","partial"].includes(o.status);
function purchaseTable(orders,{grouped=false,readOnly=false,pdf=false}={}) {
  const actions=!readOnly&&(!grouped||purchaser());
  return table(["Sifariş","Layihə","Material","#Miqdar","#Qəbul","#Qalan","Qiymət / cəmi","Status","Göndəriş / gözlənilən tarix",...(actions?["Əməliyyat"]:[]),...(pdf?["PDF"]:[])],orders.map(o=>row([
    cell((o.dispatched_at?'<button class="table-link" data-action="document.order:'+o.id+'">'+purchaseCode(o.id)+'</button>':'<strong>'+purchaseCode(o.id)+'</strong>')+(o.request_id?'<small><button class="table-link" data-action="request.open:'+o.request_id+'">'+code(o.request_id)+'</button>'+(o.batch_id?' · '+(o.dispatched_at?'<button class="table-link" data-action="document.batch:'+o.batch_id+'">'+batchCode(o.batch_id)+'</button>':batchCode(o.batch_id)):"")+'</small>':"")+(o.reference?'<small>'+esc(o.reference)+'</small>':"")),cell(esc(o.project_name||"Köhnə sifariş")),
    cell('<strong>'+esc(o.material_name)+'</strong><small>'+esc(o.code)+' · '+esc(o.unit)+'</small>'+(o.supplier?'<small>'+esc(o.supplier)+'</small>':"")),
    numeric(o.quantity),numeric(o.received),numeric(o.status==="cancelled"?0:o.quantity-o.received),
    cell(esc(money(o.unit_price))+'<small>Cəmi: '+esc(money(o.total_price))+'</small>'),
    cell(badge(...orderStatus(o))+(isLate(o)?'<small>'+badge("Gecikir","red")+'</small>':"")),
    cell(esc(o.dispatched_at?date(o.dispatched_at):"—")+(o.dispatcher?'<small>'+esc(o.dispatcher)+'</small>':"")+(o.expected_date?'<small>Gözlənilir: '+esc(o.expected_date)+'</small>':"")),
    ...(actions?[cell(isOpenPurchase(o)?(!grouped&&canReceivePurchase(o)?button("Qəbul et","purchase.receive:"+o.id,"check","small primary"):"")+
      (purchaser()?!o.dispatched_at?button("Yola sal","purchase.dispatch:"+o.id,"arrow","small primary")+button("Ləğv et","purchase.cancel:"+o.id,"","small danger"):button("Ləğv et","purchase.cancel:"+o.id,"","small danger"):""):"—")]:[]),
    ...(pdf?[cell(o.dispatched_at?button("PDF yüklə","purchase.pdf.order:"+o.id,"download","small"):"—")]:[])
  ])));
}
function dispatchDocumentOrders(kind,id){
  return (state.purchase_orders||[]).filter(o=>o.dispatched_at&&(kind==="batch"?o.batch_id===Number(id):o.id===Number(id)));
}
function openDocument(kind,id,renderNow=true,backSection=section,backRequest=selectedRequest){
  if(!supplyVisible())return;
  documentView={kind,id:Number(id),backSection:backSection==="document"?"requests":backSection,backRequest};
  section="document";search="";onlyShort=false;
  if(renderNow)render();
}
function documentPage(){
  const doc=documentView;
  if(!doc)return empty("Sənəd tapılmadı.");
  const {kind,id}=doc;
  const req=kind==="request"?state.requests.find(r=>r.id===id&&r.mode==="project"):null;
  const orders=kind==="request"?[]:dispatchDocumentOrders(kind,id);
  if(!req&&!orders.length)return title("Sənəd tapılmadı","",button("Geri","document.back","back"))+empty("Göndəriş və ya tələbnamə mövcud deyil.");
  const first=orders[0],docCode=req?code(id):kind==="batch"?batchCode(id):purchaseCode(id);
  const docTitle=req?"Material tələbnaməsi":"Material göndəriş sənədi";
  const actions=button("Geri","document.back","back")+button("Excel yüklə",req?"request.excel:"+id:"document.excel","download","outline")+button(req?"Çap et / PDF":"Çap et","document.print","list","outline")+(req?"":button("PDF yüklə","document.pdf","download","primary"));
  const pair=(label,value)=>'<div><span>'+esc(label)+'</span><strong>'+esc(value||"—")+'</strong></div>';
  const meta=req?pair("Layihə",req.project_name)+pair("Yaradan",req.creator)+pair("Tarix",date(req.created_at))+pair("Status",requestDisplay(req)[0])+pair("Qeyd",req.note):
    pair("Layihə",first.project_name)+pair("Tələbnamə",first.request_id?code(first.request_id):"Tələbnaməsiz alış")+pair("Göndərən",[...new Set(orders.map(o=>o.dispatcher||o.creator))].join(", "))+pair("Göndəriş tarixi",[...new Set(orders.map(o=>date(o.dispatched_at)))].join(" · "))+pair("Gözlənilən çatdırılma",[...new Set(orders.map(o=>o.expected_date).filter(Boolean))].join(", "))+pair("Qeyd",[...new Set(orders.map(o=>o.note).filter(Boolean))].join("; "));
  let body,foot;
  if(req){
    body=table(["Material","Vahid","#Tələb","#Layihə qalığı","#Təmin olunub","#Sifarişdə","#Göndərilib","#Yolda","#Qəbul","#Alınmalıdır","#Tələbdən qalan"],readiness(req).map(l=>row([
      cell('<strong>'+esc(l.m.name)+'</strong><small>'+esc(l.m.code)+'</small>'),cell(esc(l.m.unit)),numeric(l.quantity),numeric(l.stock),numeric(l.ready),numeric(l.procurement?.ordered||0),numeric(l.procurement?.sent||0),numeric(l.procurement?.in_transit||0),numeric(l.procurement?.received||0),numeric(openRequest(req)?toOrder(l):0),numeric(l.short)
    ])));
    foot="İlkin tələb miqdarı saxlanılır. Qalıq və təchizat vəziyyəti sənədin açıldığı andakı məlumatdır.";
  }else{
    const known=orders.filter(o=>o.total_price!=null),total=known.reduce((sum,o)=>sum+o.total_price,0),missing=orders.length-known.length;
    body=table(["Sifariş","Material","Satıcı / faktura","Vahid","#Göndərilib","#Vahid qiyməti","#Cəmi","#Qəbul","Status"],orders.map(o=>row([
      cell(esc(purchaseCode(o.id))),cell('<strong>'+esc(o.material_name)+'</strong><small>'+esc(o.code)+'</small>'),cell(esc(o.supplier||"—")+(o.reference?'<small>'+esc(o.reference)+'</small>':"")),cell(esc(o.unit)),numeric(o.quantity),cell(esc(money(o.unit_price)),"num"),cell(esc(money(o.total_price)),"num"),numeric(o.received),cell(badge(...orderStatus(o)))
    ])))+'<div class="document-total"><strong>'+esc(missing?"Məlum məbləğ":"Cəmi məbləğ")+': '+esc(money(total))+'</strong>'+(missing?'<small>'+missing+' sətirdə qiymət yoxdur.</small>':"")+'</div>';
    foot="Daxili göndəriş sənədi. Göndərilən miqdar faktiki qəbulu təsdiqləmir. Qəbul və status cari vəziyyəti göstərir.";
  }
  return '<div class="print-document-page">'+title(docTitle,docCode,actions)+'<section class="card print-document-content"><div class="document-heading"><div><p class="tag">Anbar · Tikinti layihələri</p><h2>'+esc(docTitle)+'</h2></div><strong>'+esc(docCode)+'</strong></div><div class="document-meta">'+meta+'</div>'+body+'<div class="document-foot">'+esc(foot)+'</div></section></div>';
}
async function exportDispatchDocument(doc){
  const key=doc.kind==="batch"?"batch_id":"order_id";
  const response=await fetch("/api/dispatch-export?"+key+"="+encodeURIComponent(doc.id));
  if(!response.ok){const data=await response.json();const err=new Error(data.error||"Excel ixracı alınmadı.");err.status=response.status;throw err;}
  const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download=(doc.kind==="batch"?batchCode(doc.id):purchaseCode(doc.id))+".xlsx";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function downloadDispatchPdf(kind,id){
  const key=kind==="batch"?"batch_id":"order_id";
  const response=await fetch("/api/dispatch-pdf?"+key+"="+encodeURIComponent(id));
  if(!response.ok){const data=await response.json(),err=new Error(data.error||"PDF yüklənmədi.");err.status=response.status;throw err;}
  saveDownloadedFile(await response.blob(),(kind==="batch"?batchCode(id):purchaseCode(id))+".pdf");
}
function saveDownloadedFile(blob,filename){
  const url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function requestPurchaseHistory(orders){
  const groups=new Map();
  for(const o of orders){
    const key=o.batch_id?"b"+o.batch_id:"o"+o.id;
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(o);
  }
  return [...groups.values()].map(items=>{
    const first=items[0],known=items.every(o=>o.total_price!=null);
    return '<div class="dispatch-group"><div class="card-head"><div><strong>'+esc(first.batch_id?batchCode(first.batch_id):purchaseCode(first.id))+'</strong><small class="tag"> · '+esc(date(first.created_at))+' · '+esc(first.creator||"")+'</small></div>'+
      (known?'<strong>Cəmi: '+esc(money(items.reduce((sum,o)=>sum+o.total_price,0)))+'</strong>':"")+
      (dispatchDocumentOrders(first.batch_id?"batch":"order",first.batch_id||first.id).length?button("Göndəriş sənədi","document."+(first.batch_id?"batch":"order")+":"+(first.batch_id||first.id),"list","small outline")+button("PDF yüklə","purchase.pdf."+(first.batch_id?"batch":"order")+":"+(first.batch_id||first.id),"download","small outline"):"")+
      (items.some(canReceivePurchase)?button("Materialları qəbul et",first.batch_id?"purchase.receive.batch:"+first.batch_id:"purchase.receive:"+first.id,"check","small primary"):"")+'</div>'+purchaseTable(items,{grouped:true})+(first.note?'<div class="dispatch-note">'+esc(first.note)+'</div>':"")+'</div>';
  }).join("");
}
const purchaseMatches = o => matches(purchaseCode(o.id),o.request_id?code(o.request_id):"",o.batch_id?batchCode(o.batch_id):"",o.project_name,o.material_name,o.code,o.supplier,o.reference,orderStatus(o)[0]);
function expectedGoodsPage() {
  const orders=state.purchase_orders||[],open=orders.filter(isOpenPurchase),history=orders.filter(o=>!isOpenPurchase(o));
  return title("Satınalmalar","Təchizatçı tərəfindən sifariş edilmiş materiallar və layihəyə faktiki qəbul",button("Satınalma hesabatı","purchase.report","chart","outline"))+
    stats(stat("Açıq sifarişlər",open.length,"clock","amber"),stat("Qismən qəbul",open.filter(o=>o.status==="partial").length,"transfer"),stat("Tam qəbul",history.filter(o=>o.status==="completed").length,"check","green"),stat("Ləğv edilib",history.filter(o=>o.status==="cancelled").length,"cross","red"))+
    card('<h2>Qəbul gözləyən sifarişlər</h2>'+searchBox(),open.filter(purchaseMatches).length?requestPurchaseHistory(open.filter(purchaseMatches)):empty("Qəbul gözləyən sifariş yoxdur."))+
    card('<h2>Bağlanmış sifarişlər</h2>',purchaseTable(history.filter(purchaseMatches),{readOnly:true,pdf:true}));
}
function supplyPage() {
  const shortage=state.shortages||[], orders=state.purchase_orders||[];
  const unassigned=shortage.filter(s=>s.to_order>0);
  const open=orders.filter(isOpenPurchase);
  const completed=orders.filter(o=>o.status==="completed");
  if(buyer())return title("Satınalmalar","Tələbnamələr üzrə göndərişlər və qəbul vəziyyəti",button("Tələbnamədən seç","show.requests","arrow","primary")+button("Tələbnaməsiz alış","purchase.add","plus","outline")+button("Satınalma hesabatı","purchase.report","chart","outline"))+
    stats(stat("Sifarişdə",open.filter(o=>!o.dispatched_at).length,"clock"),stat("Yoldadır",open.filter(o=>o.dispatched_at).length,"transfer","amber"),stat("Tam qəbul",completed.length,"check","green"),stat("Gecikir",open.filter(isLate).length,"alert","red"))+
    card('<h2>Açıq satınalmalar</h2>'+searchBox(),purchaseTable(open.filter(purchaseMatches),{pdf:true}))+
    card('<h2>Bağlanmış satınalmalar</h2>',purchaseTable(orders.filter(o=>!isOpenPurchase(o)&&purchaseMatches(o)),{pdf:true}));
  const shortagesTable=table(["Layihə","Material","#Qalan tələb","#Layihə qalığı","#Çatışmır","#Yolda","#Sifarişdə","#Alınmalıdır",...(purchaser()?["Əməliyyat"]:[])],shortage.filter(s=>matches(s.material_name,s.code,s.project_name)).map(s=>row([
    cell(esc(s.project_name)),
    cell('<strong>'+esc(s.material_name)+'</strong><small>'+esc(s.code)+' · '+esc(s.unit)+' · '+s.request_count+' tələbnamə</small>'),
    numeric(s.required),numeric(s.stock),numeric(s.shortage,"short"),numeric(s.in_transit),numeric(s.ordered),numeric(s.to_order,s.to_order?"short":""),
    ...(purchaser()?[cell(s.to_order?button("Sifariş et","purchase.add:"+s.project_id+","+s.material_id,"plus","small primary"):badge("Təmin olunur","green"))]:[])
  ],s.to_order?"row-amber":"row-green")));
  const ordersTable=purchaseTable(orders.filter(purchaseMatches));
  return title("Təchizat","Tələbnamələrdən avtomatik hesablanan material çatışmazlığı",button("Satınalma hesabatı","purchase.report","chart","outline")+(purchaser()?button("Satınalma yarat","purchase.add","plus","primary"):""))+
    stats(stat("Çatışmayan çeşid",shortage.length,"alert","red"),stat("Alınmalıdır",unassigned.length,"clock","amber"),stat("Açıq sifarişlər",open.length,"transfer"),stat("Tam qəbul",completed.length,"check","green"))+
    card('<h2>Satınalma tələbatı</h2>'+searchBox(),shortagesTable)+
    card('<h2>Satınalma sifarişləri</h2>',ordersTable);
}
const REPORT_STATUS_OPTIONS=[["all","Hamısı"],["sent","Göndərilib / qəbul edilib"],["ordered","Sifariş edilib"],["transit","Yoldadır"],["partial","Qismən qəbul edilib"],["completed","Tam qəbul edilib"],["cancelled","Ləğv edilib"]];
const newPurchaseReportFilters=()=>({project:"",category:"",material:"",query:"",from:"",to:"",status:"sent"});
let purchaseReportFilters=newPurchaseReportFilters();
const reportDateFormatter=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Baku",year:"numeric",month:"2-digit",day:"2-digit"});
const reportDateKey=value=>{
  if(!value)return "";
  const d=new Date(value);if(Number.isNaN(d.getTime()))return "";
  const parts=Object.fromEntries(reportDateFormatter.formatToParts(d).map(p=>[p.type,p.value]));
  return parts.year+"-"+parts.month+"-"+parts.day;
};
const reportStatusMatches=(o,status)=>status==="all"||status==="sent"&&(!!o.dispatched_at||o.received>0)||status==="ordered"&&o.status==="ordered"&&!o.dispatched_at||status==="transit"&&isOpenPurchase(o)&&!!o.dispatched_at&&o.received<o.quantity||["partial","completed","cancelled"].includes(status)&&o.status===status;
function reportMetrics(o){
  const cancelled=o.status==="cancelled",sent=o.dispatched_at?o.quantity:o.received;
  return {quantity:o.quantity,sent,received:o.received,transit:cancelled?0:Math.max(sent-o.received,0),cancelled:cancelled?o.quantity-o.received:0,
    cost:cancelled?(o.received===0?0:o.received_price):o.total_price};
}
function reportMaterialOptions(filters=purchaseReportFilters){
  const purchased=new Set((state.purchase_orders||[]).filter(o=>!filters.project||String(o.project_id??"legacy")===filters.project).map(o=>o.material_id));
  const query=requestSearchKey(filters.query).trim().split(/\s+/).filter(Boolean);
  return state.materials.filter(m=>purchased.has(m.id)&&(!filters.category||m.category===filters.category)&&query.every(t=>requestSearchKey([m.name,m.code].join(" ")).includes(t))).sort((a,b)=>a.name.localeCompare(b.name,"az"));
}
function filteredPurchaseOrders(filters=purchaseReportFilters){
  if(filters.from&&filters.to&&filters.from>filters.to)return [];
  const ids=new Set(reportMaterialOptions(filters).map(m=>m.id));
  return (state.purchase_orders||[]).filter(o=>{
    const day=filters.from||filters.to?reportDateKey(o.dispatched_at||o.created_at):"";
    return ids.has(o.material_id)&&(!filters.project||String(o.project_id??"legacy")===filters.project)&&(!filters.material||String(o.material_id)===filters.material)&&
      (!filters.from||day>=filters.from)&&(!filters.to||day<=filters.to)&&reportStatusMatches(o,filters.status);
  });
}
function purchaseReportSummary(orders){
  const groups=new Map();
  for(const o of orders){
    if(!groups.has(o.material_id))groups.set(o.material_id,{name:o.material_name,code:o.code,unit:o.unit,quantity:0,sent:0,received:0,transit:0,cancelled:0,cost:0,unknown:0});
    const g=groups.get(o.material_id),v=reportMetrics(o);
    for(const k of ["quantity","sent","received","transit","cancelled"])g[k]+=v[k];
    if(v.cost==null)g.unknown++;else g.cost+=v.cost;
  }
  return [...groups.values()].sort((a,b)=>a.name.localeCompare(b.name,"az"));
}
const reportCost=(amount,unknown)=>unknown?(amount?money(amount)+" + qiymətsiz":"Qiymət qeyd edilməyib"):money(amount);
const reportSelect=(label,key,options,value)=>'<label class="field">'+esc(label)+'<select data-report-filter="'+key+'">'+options.map(([id,text])=>'<option value="'+esc(id)+'" '+(String(id)===value?'selected':'')+'>'+esc(text)+'</option>').join("")+'</select></label>';
const reportDayField=(label,key,value)=>'<label class="field">'+label+'<input type="date" data-report-filter="'+key+'" value="'+esc(value)+'"></label>';
function reportMaterialSelectOptions(){
  return '<option value="">Bütün materiallar</option>'+reportMaterialOptions().map(m=>'<option value="'+m.id+'" '+(String(m.id)===purchaseReportFilters.material?'selected':'')+'>'+esc(m.name+" · "+m.code)+'</option>').join("");
}
function purchaseReportDocument(orders=filteredPurchaseOrders()){
  const f=purchaseReportFilters,groups=purchaseReportSummary(orders),badDates=f.from&&f.to&&f.from>f.to;
  const selectedMaterial=f.material?material(f.material):null;
  const filters=["Layihə: "+(f.project==="legacy"?"Köhnə sifarişlər":f.project?locationName(f.project):"Hamısı"),"Kateqoriya: "+(f.category||"Hamısı"),"Material: "+(selectedMaterial?selectedMaterial.name+" · "+selectedMaterial.code:f.query||"Hamısı"),
    "Status: "+REPORT_STATUS_OPTIONS.find(([k])=>k===f.status)?.[1],"Tarix: "+(f.from||"əvvəldən")+" – "+(f.to||"bu günədək")];
  const summaryHeaders=["Material","Vahid","#Sifariş edilib","#Göndərilib","#Qəbul edilib","#Yoldadır","#Ləğv edilən qalıq","Cəmi (AZN)"];
  const summary=table(summaryHeaders,groups.map(g=>row([cell('<strong>'+esc(g.name)+'</strong><small>'+esc(g.code)+'</small>'),cell(esc(g.unit)),numeric(g.quantity),numeric(g.sent),numeric(g.received),numeric(g.transit),numeric(g.cancelled),cell(esc(reportCost(g.cost,g.unknown)))])));
  const details=table(["Sifariş / tarix","Layihə","Material","Vahid","#Sifariş","#Göndərilib","#Qəbul","#Yolda","Vahid qiyməti","Cəmi (AZN)","Status","Göndərən / satıcı"],orders.map(o=>{
    const v=reportMetrics(o);
    return row([cell('<strong>'+esc(purchaseCode(o.id))+'</strong><small>'+esc(date(o.dispatched_at||o.created_at))+'</small>'),cell(esc(o.project_name||"Köhnə sifariş")),cell('<strong>'+esc(o.material_name)+'</strong><small>'+esc(o.code)+'</small>'),cell(esc(o.unit)),numeric(v.quantity),numeric(v.sent),numeric(v.received),numeric(v.transit),cell(esc(money(o.unit_price))),cell(esc(money(v.cost))),cell(badge(...orderStatus(o))),cell(esc(o.dispatcher||o.creator||"—")+(o.supplier?'<small>'+esc(o.supplier)+'</small>':""))]);
  }));
  return '<div class="report-heading"><h2>Satınalma və göndəriş hesabatı</h2><p class="tag">Hazırlanıb: '+esc(date(new Date()))+' · '+orders.length+' sifariş sətri</p><div class="report-filter-summary">'+filters.map(v=>'<span>'+esc(v)+'</span>').join("")+'</div></div>'+
    (badDates?'<div class="error">Başlanğıc tarixi son tarixdən sonra ola bilməz.</div>':!orders.length?empty("Seçilmiş filtrlərə uyğun satınalma yoxdur."):card('<h2>Material üzrə cəmi</h2>',summary)+card('<h2>Satınalma tarixçəsi</h2>',details)+'<p class="tag report-note">Göndərilən miqdar göndəriş tarixçəsidir, faktiki qəbul ayrıca göstərilir. Ləğv edilmiş sifarişdə yalnız qəbul olunan hissənin məbləği cəmə daxil edilir. Qiymət qeyd edilməyibsə, məlum məbləğ ayrıca göstərilir. Bu hesabat ödəniş uçotu deyil.</p>');
}
function purchaseReportPage(){
  const f=purchaseReportFilters,orders=state.purchase_orders||[],purchased=new Set(orders.map(o=>o.material_id)),categories=[...new Set(state.materials.filter(m=>purchased.has(m.id)).map(m=>m.category).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"az"));
  return '<div class="purchase-report-page">'+title("Satınalma hesabatı","Materialları seçin və yalnız seçilmiş nəticələri çap edin.",button("Geri","purchase.report.back","back","outline"))+
    '<div class="card report-controls"><div class="report-filters">'+reportSelect("Layihə","project",[["","Bütün layihələr"],...projectOptions(),...(orders.some(o=>o.project_id==null)?[["legacy","Köhnə sifarişlər"]]:[])],f.project)+reportSelect("Kateqoriya","category",[["","Bütün kateqoriyalar"],...categories.map(c=>[c,c])],f.category)+
      '<label class="field">Material axtarışı<input data-report-search placeholder="Material adı və ya kodu" value="'+esc(f.query)+'" autocomplete="off"></label><label class="field">Material seç<select data-report-filter="material">'+reportMaterialSelectOptions()+'</select></label>'+
      reportDayField("Tarixdən","from",f.from)+reportDayField("Tarixədək","to",f.to)+reportSelect("Status","status",REPORT_STATUS_OPTIONS,f.status)+'</div>'+
      '<div class="report-controls-foot"><span class="tag">Tarix göndəriş tarixinə, göndərilməyibsə sifariş tarixinə əsaslanır.</span><div class="actions">'+button("Filtrləri təmizlə","purchase.report.reset","","small")+button("Çap et","purchase.report.print","list","outline")+button("Excel yüklə","purchase.report.excel","download","outline")+button("PDF yüklə","purchase.report.pdf","download","primary")+'</div></div></div>'+
      '<div id="purchase-report-document" class="purchase-report-document">'+purchaseReportDocument()+'</div></div>';
}
function refreshPurchaseReport(updateMaterials=false){
  if(updateMaterials){
    const options=reportMaterialOptions();
    if(!options.some(m=>String(m.id)===purchaseReportFilters.material))purchaseReportFilters.material="";
    document.querySelector('[data-report-filter="material"]').innerHTML=reportMaterialSelectOptions();
  }
  document.querySelector("#purchase-report-document").innerHTML=purchaseReportDocument();
}
async function exportPurchaseReport(orders,pdf=false){
  const response=await fetch(pdf?"/api/purchase-report-pdf":"/api/purchase-report-export",{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":state.user.csrf},body:JSON.stringify({order_ids:orders.map(o=>o.id)})});
  if(!response.ok){const data=await response.json(),err=new Error(data.error||(pdf?"PDF yüklənmədi.":"Excel ixracı alınmadı."));err.status=response.status;throw err;}
  saveDownloadedFile(await response.blob(),"satinalma-hesabati."+(pdf?"pdf":"xlsx"));
}
function contractorsPage(){
  const companies=state.contractors||[], issues=state.contractor_issues||[];
  const actions=catalog()?button("Podratçı əlavə et","contractor.add","plus","outline")+button("Material təhvil ver","contractor.issue","arrow","primary"):"";
  return title("Podratçılar","Layihələrdən podratçı şirkətlərə verilən materiallar",actions)+
    stats(stat("Podratçılar",companies.length,"users"),stat("Təhvillər",issues.length,"transfer","green"),stat("Qaytarılma qeydləri",issues.filter(i=>i.lines.some(l=>l.returned>0)).length,"clock","amber"),stat("Tam qaytarılıb",issues.filter(i=>i.lines.every(l=>l.returned===l.quantity)).length,"check","green"))+
    card('<h2>Material təhvilləri</h2>'+searchBox(),table(["Təhvil","Layihə","Podratçı","Material çeşidi","Təhvil alan","Vəziyyət","Tarix","Sənəd"],issues.filter(i=>matches(issueCode(i.id),i.project_name,i.contractor_name,i.receiver,i.reference,...i.lines.map(l=>l.material_name))).map(i=>row([
      cell('<button class="table-link" data-action="contractor.open:'+i.id+'">'+issueCode(i.id)+'</button>'+(i.request_id?'<small>'+code(i.request_id)+'</small>':"")),cell(esc(i.project_name)),cell(esc(i.contractor_name)),cell(String(i.lines.length),"num"),cell(esc(i.receiver||"—")),cell(badge(...issueStatus(i))),cell(esc(date(i.created_at))),cell(button("PDF yüklə","contractor.pdf:"+i.id,"download","small"))
    ]))))+
    card('<h2>Podratçı şirkətlər</h2>',table(["Şirkət","Əlaqələndirici","Telefon","Təhvil sayı"],companies.filter(c=>matches(c.name,c.contact,c.phone)).map(c=>row([
      cell('<strong>'+esc(c.name)+'</strong>'),cell(esc(c.contact||"—")),cell(esc(c.phone||"—")),cell(String(issues.filter(i=>i.contractor_id===c.id).length),"num")
    ]))));
}
async function downloadContractorPdf(id){
  const response=await fetch("/api/contractor-pdf?issue_id="+encodeURIComponent(id));
  if(!response.ok){const data=await response.json(),err=new Error(data.error||"PDF yüklənmədi.");err.status=response.status;throw err;}
  const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");
  a.href=url;a.download=issueCode(id)+".pdf";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function contractorDetail(){
  const i=(state.contractor_issues||[]).find(x=>x.id===selectedIssue);
  if(!i)return empty("Təhvil tapılmadı.");
  const canReturn=catalog()&&i.lines.some(l=>l.quantity>l.returned);
  return title("Podratçıya təhvil · "+issueCode(i.id),i.project_name+" → "+i.contractor_name,button("Geri","show.contractors","back")+button("PDF yüklə","contractor.pdf:"+i.id,"download","primary")+(canReturn?button("Material qaytar","contractor.return:"+i.id,"back","outline"):""))+
    card('<h2>Verilmiş materiallar</h2>'+badge(...issueStatus(i)),table(["Material","#Təhvil verilib","#Qaytarılıb","#Xalis verilən","Vahid"],i.lines.map(l=>row([
      cell('<strong>'+esc(l.material_name)+'</strong><small>'+esc(l.code)+'</small>'),numeric(l.quantity),numeric(l.returned),numeric(l.quantity-l.returned),cell(esc(l.unit))
    ]))))+
    card('<h2>Təhvil məlumatları</h2>','<div class="card-body grid-two"><div><p class="tag">Təhvil verən</p><strong>'+esc(i.creator)+'</strong></div><div><p class="tag">Təhvil alan</p>'+esc(i.receiver||"—")+'</div><div><p class="tag">Təhvil sənədi</p>'+esc(i.reference||"—")+'</div><div><p class="tag">Tələbnamə</p>'+esc(i.request_id?code(i.request_id):"—")+'</div><div><p class="tag">Tarix</p>'+esc(date(i.created_at))+'</div><div><p class="tag">Qeyd</p>'+esc(i.note||"—")+'</div></div>')+
    card('<h2>Təhvil və qaytarılma tarixçəsi</h2>',movementTable(i.history||[]));
}
function movementTable(items) {
  return table(["Tarix","Əməliyyat","Material","Miqdar","Haradan","Haraya","Məsul şəxs","Sənəd"],items.map(m=>row([
    cell(esc(date(m.created_at))),cell(badge(moveLabel(m),m.kind==="receipt"?"green":m.kind==="consumption"?"amber":"blue")),cell('<strong>'+esc(m.material_name)+'</strong><small>'+esc(m.code)+'</small>'),
    cell(esc(n(m.quantity))+" "+esc(m.unit)),cell(esc(moveSource(m))),cell(esc(moveDestination(m))),cell(esc(m.actor)),cell(esc(m.reference||"—"))
  ])));
}
function movementsPage() {
  return title("Material hərəkətləri","Qəbul, transfer və istifadə tarixçəsi",(manualReceipt()?button("Mədaxil","receipt","plus","primary"):"")+(warehouse()?button("Transfer","transfer","transfer","outline"):"")+(warehouse()||requester()?button("İstifadə","consumption","box"):""))+
    card('<h2>Hərəkətlər</h2>'+searchBox(),movementTable(state.movements.filter(m=>matches(m.material_name,m.code,moveSource(m),moveDestination(m),m.actor,m.reference,moveLabel(m)))));
}
function reportsPage() {
  return title("Hesabatlar","Layihə qalıqları və material hərəkətləri",button("Qalıqları CSV","export.stock","download","outline")+button("Hərəkətləri CSV","export.moves","download","primary")+(contractorVisible()?button("Podratçı təhvilləri CSV","export.contractors","download","outline"):""))+
    card('<h2>Layihələr üzrə material qalığı</h2>',table(["Layihə","Material","Kod","#Qalıq","Vahid"],state.locations.flatMap(l=>state.materials.filter(m=>balance(m.id,l.id)>0).map(m=>row([cell(esc(locationLabel(l))),cell(esc(m.name)),cell(esc(m.code)),numeric(balance(m.id,l.id)),cell(esc(m.unit))])))))+
    card('<h2>Yolda qalan materiallar</h2>'+button("CSV ixrac","export.transit","download","small"),table(["Göndəriş","Material","Haradan","Haraya","#Yolda","Vahid"],(state.shipments||[]).flatMap(sh=>sh.lines.filter(l=>l.quantity>l.received).map(l=>row([cell('<button class="table-link" data-action="shipment.open:'+sh.id+'">'+shipmentCode(sh.id)+'</button>'),cell(esc(l.material_name)),cell(esc(sh.source)),cell(esc(sh.destination)),numeric(l.quantity-l.received),cell(esc(l.unit))])))));
}
function usersPage() {
  return title("İstifadəçilər","Rol və giriş səlahiyyətləri",button("İstifadəçi əlavə et","user.add","plus","primary"))+
    card('<h2>Komanda</h2>',table(["Ad soyad","İstifadəçi adı","Rol","Status",""],state.users.map(u=>row([cell(esc(u.name)),cell(esc(u.username)),cell(esc(state.roles[u.role]||u.role)),cell(badge(u.active?"Aktiv":"Deaktiv",u.active?"green":"red")),cell(u.id===state.user.id?"—":button("Rolu dəyiş","user.role:"+u.id,"","small"))]))));
}
function field(label,name,type="text",value="",required=true,extra="") {
  return '<label class="field">'+esc(label)+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+(required?"required ":"")+extra+'></label>';
}
function select(label,name,options,required=true,selected="") {
  return '<label class="field">'+esc(label)+'<select name="'+name+'" '+(required?"required":"")+'><option value="">Seçin</option>'+options.map(([key,value])=>'<option value="'+esc(key)+'" '+(String(key)===String(selected)?"selected":"")+'>'+esc(value)+'</option>').join("")+'</select></label>';
}
const matOptions=()=>state.materials.map(m=>[m.id,m.name+" / "+m.code+" · "+m.unit]);
const projectOptions=()=>projects().map(l=>[l.id,l.name]);
const textArea=()=>'<label class="field">Qeyd<textarea name="note" maxlength="500"></textarea></label>';
const quantityField=(name="quantity",value="",max="")=>field("Miqdar",name,"number",value,true,'min="0.001" step="0.001" '+(max?'max="'+max+'"':""));
const priceField=(name="unit_price",value="")=>field("Vahid qiyməti (AZN)",name,"number",value,true,'min="0" max="10000000" step="0.01"');
function openModal(name,body,handler,submitLabel="Yadda saxla") {
  modalSubmit=handler;
  content.innerHTML='<div class="modal-head"><h2>'+esc(name)+'</h2>'+button("","modal.close","close","small")+'</div><div class="modal-body">'+body+'<div id="modal-error" class="error"></div></div><div class="modal-foot">'+button("Ləğv et","modal.close")+'<button class="btn primary" type="submit">'+esc(submitLabel)+'</button></div>';
  dialog.showModal();
}
const perform=async (action,values)=>api("/api/action",{action,...values});
function addForm(action,name,body) {openModal(name,body,async values=>perform(action,values));}
const SUPPLY_MAX_ROWS=200;
let supplyDraft=null;
function newSupplyDraft(lines){
  return {lines:new Map(lines.map(l=>[l.id,l])),rows:new Map(lines.map(l=>[String(l.id),l.id])),next:0};
}
function supplyRow(l,key,extra=false,initial=String(toOrder(l)/1000)){
  const m=material(l.material_id),name=esc(m.name),id=l.id;
  const disabled=extra?"":" disabled",checked=extra?" checked":"";
  const input=(label,attr,name,placeholder,max)=>'<input type="text" name="'+name+'_'+key+'" '+attr+' aria-label="'+esc(m.name+" "+label)+'" maxlength="'+max+'" placeholder="'+placeholder+'" autocomplete="off"'+(attr==="data-supply-supplier"?' list="supply-sellers"':"")+disabled+'>';
  return '<tr data-supply-row data-supply-line="'+id+'" data-supply-key="'+key+'"'+(extra?' class="supply-split selected"':"")+'><td data-label="Seç"><input type="checkbox" name="choose_'+key+'" data-supply-check aria-label="'+name+' seç"'+checked+'></td>'+
    '<td class="supply-material" data-label="Material"><strong>'+name+'</strong><small>'+esc(m.code)+' · '+esc(m.unit)+'</small>'+
    (extra?'<button type="button" data-supply-remove class="table-link supply-remove">'+icon("close")+' Satıcını sil</button>':'<button type="button" class="table-link supply-add" data-supply-add="'+id+'">'+icon("plus")+' Satıcı əlavə et</button>')+'</td>'+
    '<td class="num supply-available" data-label="Alınmalı">'+(extra?'—':esc(n(toOrder(l)))+'<small data-supply-progress></small>')+'</td>'+
    '<td data-label="Miqdar"><input type="number" name="qty_'+key+'" data-supply-qty aria-label="'+name+' miqdarı" min="0.001" max="'+toOrder(l)/1000+'" step="0.001" value="'+esc(initial)+'"'+disabled+' required></td>'+
    '<td data-label="Vahid qiyməti (AZN)"><input type="number" name="price_'+key+'" data-supply-price aria-label="'+name+' vahid qiyməti" min="0" max="10000000" step="0.01" placeholder="0.00"'+disabled+' required></td>'+
    '<td data-label="Satıcı">'+input("satıcı","data-supply-supplier","supplier","Satıcı adı",160)+'</td>'+
    '<td data-label="Faktura №">'+input("faktura nömrəsi","data-supply-reference","reference","Faktura №",100)+'</td>'+
    '<td class="num" data-label="Cəmi" data-supply-total>—</td></tr>';
}
function supplyAllocations(draft,values){
  const selected=[],totals=new Map();
  for(const [key,id] of draft.rows){
    if(values["choose_"+key]!=="on")continue;
    const quantity=values["qty_"+key],amount=Math.round(Number(quantity)*1000);
    if(!Number.isSafeInteger(amount)||amount<=0||Math.abs(Number(quantity)*1000-amount)>0.0001)throw new Error("Miqdarı düzgün daxil edin.");
    const total=(totals.get(id)||0)+amount;
    if(total>toOrder(draft.lines.get(id)))throw new Error(material(draft.lines.get(id).material_id).name+": satıcılar üzrə seçilən cəmi miqdar alınmalı miqdarı keçə bilməz.");
    totals.set(id,total);
    selected.push({line_id:id,quantity,unit_price:values["price_"+key],supplier:(values["supplier_"+key]||"").trim(),reference:(values["reference_"+key]||"").trim()});
  }
  if(!selected.length)throw new Error("Ən azı bir material işarələyin.");
  if(selected.length>SUPPLY_MAX_ROWS)throw new Error("Bir göndərişdə maksimum "+SUPPLY_MAX_ROWS+" alış sətri ola bilər.");
  return selected;
}
function supplyForm(req){
  if(!purchaser()||!openRequest(req))return;
  const lines=req.lines.filter(l=>toOrder(l)>0);
  if(!lines.length){toast("Alınmalı material qalmayıb.");return;}
  const draft=newSupplyDraft(lines);supplyDraft=draft;
  const rows=lines.map(l=>supplyRow(l,String(l.id))).join("");
  const sellers=[...new Set((state.purchase_orders||[]).map(o=>o.supplier).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"az")).slice(0,500);
  const body='<div class="notice">'+esc(req.project_name+" · "+code(req.id))+' — alınan materialları seçin, satıcını və fakturanı hər sətirdə qeyd edin. Eyni material müxtəlif satıcılardan alınıbsa, “Satıcı əlavə et” ilə miqdarı bölün.</div>'+
    '<datalist id="supply-sellers">'+sellers.map(v=>'<option value="'+esc(v)+'"></option>').join("")+'</datalist>'+
    '<div class="supply-select"><div class="supply-mobile-all"><label><input type="checkbox" data-supply-mobile-all aria-label="Hamısını seç"> Hamısını seç</label></div><div class="table-wrap"><table><thead><tr><th><input type="checkbox" data-supply-all aria-label="Hamısını seç"></th><th>Material</th><th class="num">Alınmalı</th><th>Seçilən miqdar</th><th>Vahid qiyməti (AZN)</th><th>Satıcı</th><th>Faktura №</th><th class="num">Cəmi</th></tr></thead><tbody>'+rows+'</tbody></table></div><div class="supply-total"><span data-supply-count>0 material seçilib</span><strong data-supply-sum>0,00 ₼</strong></div></div>'+
    '<div class="grid-two">'+select("Vəziyyət","send_status",[["shipped","Alınıb və yoldadır"],["ordered","Sifariş edilib, hələ göndərilməyib"]],true,"shipped")+field("Gözlənilən çatdırılma","expected_date","date","",false)+'</div>'+textArea();
  openModal("Tələbnaməyə cavab ver · "+code(req.id),body,async values=>{
    const selected=supplyAllocations(draft,values);
    const sent=values.send_status==="shipped";
    const result=await perform("request.supply",{request_id:req.id,lines:selected,send_now:sent,expected_date:values.expected_date,note:values.note});
    if(sent&&result.batch_id)openDocument("batch",result.batch_id,false,"requests",req.id);
    return result;
  },"Anbar müdirinə göndər");
}
function addSupplySeller(id){
  const l=supplyDraft?.lines.get(id);
  if(!l||busy)return;
  if(supplyDraft.rows.size>=supplyDraft.lines.size+SUPPLY_MAX_ROWS){document.querySelector("#modal-error").textContent="Bir göndərişdə maksimum "+SUPPLY_MAX_ROWS+" alış sətri seçilə bilər.";return;}
  const group=[...content.querySelectorAll('[data-supply-row][data-supply-line="'+id+'"]')];
  if(!group.length)return;
  const selected=group.filter(row=>row.querySelector("[data-supply-check]").checked);
  const occupied=selected.reduce((sum,row)=>sum+Math.round((Number(row.querySelector("[data-supply-qty]").value)||0)*1000),0);
  const remaining=Math.max(0,toOrder(l)-occupied);
  const key=id+"_s"+(++supplyDraft.next);
  supplyDraft.rows.set(key,id);
  group[group.length-1].insertAdjacentHTML("afterend",supplyRow(l,key,true,remaining?String(remaining/1000):""));
  refreshSupplySelection();
  content.querySelector('[name="qty_'+key+'"]').focus();
}
function removeSupplySeller(target){
  if(busy)return;
  const row=target.closest("[data-supply-row]");
  if(!row||!row.matches(".supply-split"))return;
  supplyDraft.rows.delete(row.dataset.supplyKey);row.remove();refreshSupplySelection();
}
function refreshSupplySelection(){
  const wrapper=content.querySelector(".supply-select");
  if(!wrapper||!supplyDraft)return;
  let sum=0,count=0,priced=true,over=false;
  const totals=new Map(),selected=new Set();
  const rows=[...wrapper.querySelectorAll("[data-supply-row]")];
  for(const row of rows){
    const id=Number(row.dataset.supplyLine),check=row.querySelector("[data-supply-check]"),q=row.querySelector("[data-supply-qty]"),p=row.querySelector("[data-supply-price]");
    for(const input of row.querySelectorAll("[data-supply-qty],[data-supply-price],[data-supply-supplier],[data-supply-reference]"))input.disabled=!check.checked;
    row.classList.toggle("selected",check.checked);
    const valid=check.checked&&q.value!==""&&p.value!==""&&q.validity.valid&&p.validity.valid;
    const cents=valid?(BigInt(Math.round(Number(q.value)*1000))*BigInt(Math.round(Number(p.value)*100))+500n)/1000n:null;
    const total=cents!==null&&cents<=10000000000000n?Number(cents):null;
    row.querySelector("[data-supply-total]").textContent=money(total);
    if(check.checked){
      count++;selected.add(id);
      if(total==null)priced=false;else sum+=total;
      totals.set(id,(totals.get(id)||0)+Math.round((Number(q.value)||0)*1000));
    }
  }
  for(const row of rows){
    const id=Number(row.dataset.supplyLine),maximum=toOrder(supplyDraft.lines.get(id)),amount=totals.get(id)||0,excess=amount>maximum;
    over=over||excess;row.classList.toggle("supply-excess",excess);
    const progress=row.querySelector("[data-supply-progress]");
    if(progress)progress.textContent=excess?"Artıq: "+n(amount-maximum):selected.has(id)?"Seçilib: "+n(amount)+" / "+n(maximum):"";
  }
  for(const all of wrapper.querySelectorAll("[data-supply-all],[data-supply-mobile-all]")){
    all.checked=count===rows.length;
    all.indeterminate=count>0&&count<rows.length;
  }
  wrapper.querySelector("[data-supply-count]").textContent=selected.size+" material · "+count+" alış sətri";
  wrapper.querySelector("[data-supply-sum]").textContent=over?"Alınmalı miqdarı yoxlayın":priced?money(sum):"Miqdar və qiymətləri daxil edin";
}
function receiveBatchForm(batch){
  const orders=(state.purchase_orders||[]).filter(o=>o.batch_id===batch&&canReceivePurchase(o));
  if(!orders.length){toast("Qəbul gözləyən material yoxdur.");return;}
  openModal("Materialları qəbul et · "+batchCode(batch),'<div class="notice">'+esc(orders[0].project_name+" · "+code(orders[0].request_id))+' — yalnız faktiki gələn miqdarı yazın. Gəlməyən material üçün 0 qeyd edin.</div>'+
    orders.map(o=>field(o.material_name+(o.supplier?" · "+o.supplier:"")+(o.reference?" · "+o.reference:"")+" · "+purchaseCode(o.id)+" · "+o.unit+" (maks. "+n(o.quantity-o.received)+")","receive_"+o.id,"number","0",true,'min="0" max="'+(o.quantity-o.received)/1000+'" step="0.001"')).join("")+
    field("Təhvil sənədinin nömrəsi (istəyə görə)","reference","text","",false)+textArea(),async v=>{
      const lines=orders.map(o=>({purchase_id:o.id,quantity:v["receive_"+o.id]})).filter(l=>Number(l.quantity)>0);
      if(!lines.length)throw new Error("Faktiki qəbul edilmiş miqdarı daxil edin.");
      return perform("purchase.receive_batch",{batch_id:batch,lines,reference:v.reference,note:v.note});
    },"Qəbulu təsdiqlə");
}
function materialCategories(){
  return [...new Set(state.materials.map(m=>m.category).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"az"));
}
function materialCategoryFields(){
  return '<div class="material-category-picker"><div class="material-category-select"><label class="field">Kateqoriya<select name="category" data-material-category><option value="">Kateqoriyasız</option>'+materialCategories().map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join("")+'</select></label><button type="button" class="btn outline" data-category-toggle aria-expanded="false" aria-controls="new-category-field">'+icon("plus")+'Yeni kateqoriya</button></div><div id="new-category-field" hidden><label class="field">Yeni kateqoriyanın adı<input type="text" name="new_category" placeholder="Məsələn, Santexnika" maxlength="80" autocomplete="off" required disabled></label></div></div>';
}
function materialCategoryValue(values){
  if(values.new_category===undefined)return values.category||"";
  const name=values.new_category.trim();
  if(!name||name.length>80)throw new Error("Yeni kateqoriyanın adını daxil edin (maksimum 80 simvol).");
  const key=v=>v.trim().toLocaleLowerCase("az");
  return materialCategories().find(c=>key(c)===key(name))||name;
}
function toggleMaterialCategory(target){
  const area=content.querySelector("#new-category-field"),select=content.querySelector("[data-material-category]"),input=area.querySelector("input");
  const adding=area.hidden;
  area.hidden=!adding;input.disabled=!adding;select.disabled=adding;
  target.setAttribute("aria-expanded",String(adding));
  target.innerHTML=adding?"Mövcud kateqoriya seç":icon("plus")+"Yeni kateqoriya";
  if(adding)input.focus();else select.focus();
}
const planField=(value="")=>field("Planlaşdırılan miqdar","planned_quantity","number",value,false,'min="0" max="1000000000" step="0.001" placeholder="Məsələn, 5000"');
function materialPlanForm(pid,mid){
  if(!catalog())return;
  const m=material(mid),p=(state.project_materials||[]).find(x=>x.project_id===pid&&x.material_id===mid);
  if(!m||!p)return;
  openModal("Planlaşdırılan miqdar · "+m.name,'<div class="notice">'+esc(locationName(pid))+' · '+esc(m.unit)+'</div>'+planField(p.planned_quantity==null?"":String(p.planned_quantity/1000)),async values=>perform("material.plan",{project_id:pid,material_id:mid,planned_quantity:values.planned_quantity}));
}
function materialForm(existing=false) {
  if(!ensureProjects())return;
  const fields=existing?select("Material","material_id",matOptions())+planField():field("Material adı","name")+field("Kod / SKU (avtomatik yaradıla bilər)","code","text","",false)+materialCategoryFields()+field("Ölçü vahidi","unit","text","ədəd")+planField()+field("Minimum qalıq həddi","minimum","number","0",true,'min="0" max="1000000000" step="0.001"');
  openModal(existing?"Mövcud materialı layihəyə əlavə et":"Material əlavə et",select("Layihə","project_id",projectOptions(),true,selectedProject())+fields,async values=>{
    let payload=values;
    if(!existing){
      const {new_category,...fields}=values;
      payload={...fields,category:materialCategoryValue(values)};
    }
    const result=await perform(existing?"material.assign":"material.add",payload);
    stockLocation=result.project_id;section="materials";return result;
  });
}
function importForm() {
  if(!ensureProjects())return;
  openModal("Excel ilə material yüklə",select("Layihə","project_id",projectOptions(),true,selectedProject())+'<div class="notice">Excel (.xlsx) və ya UTF-8 CSV. Vacib sütunlar: material adı və ölçü vahidi (name, unit). Kod, kateqoriya, planlaşdırılan miqdar (planned_quantity) və minimum qalıq həddi seçimlidir. Kataloq qalıq yaratmır.</div>'+button("CSV şablonu","template","download","outline")+'<label class="field">Fayl<input type="file" name="file" accept=".xlsx,.csv" required></label>',async (values,form)=>{
    const f=form.elements.file.files[0];if(!f||f.size>5*1024*1024)throw new Error("Maksimum 5 MB fayl seçin.");
    const buffer=new Uint8Array(await f.arrayBuffer());
    let bytes="";for(let i=0;i<buffer.length;i+=8192)bytes+=String.fromCharCode(...buffer.subarray(i,i+8192));
    const result=await api("/api/import",{project_id:values.project_id,filename:f.name,data:btoa(bytes)});
    stockLocation=result.project_id;section="materials";return result;
  },"Yüklə");
}
const issueMatOptions = (pid,rid="") => {
  const req=state.requests.find(r=>r.id===Number(rid)&&r.project_id===Number(pid));
  return stockedMaterials(Number(pid)).map(m=>{
    const line=req?.lines.find(l=>l.material_id===m.id);
    const q=Math.min(balance(m.id,Number(pid)),req?(line?line.quantity-(line.issued||0):0):Infinity);
    return {m,q};
  }).filter(x=>x.q>0).map(({m,q})=>[m.id,m.name+" / "+m.code+" · mövcud "+n(q)+" "+m.unit]);
};
function issueLine(pid,rid=""){
  return '<div class="line-input"><div>'+select("Material","material_id",issueMatOptions(pid,rid))+'</div><div>'+quantityField()+'</div>'+button("","issue.line.remove","close","small")+'</div>';
}
function issueRequestSelect(pid,rid=""){
  return select("Tələbnamə (istəyə görə)","request_id",state.requests.filter(r=>r.project_id===Number(pid)&&r.mode==="project"&&r.status!=="rejected").map(r=>[r.id,code(r.id)]),false,rid);
}
function contractorIssueForm(pid=selectedProject(),rid=""){
  if(!ensureProjects())return;
  if(!(state.contractors||[]).length){toast("Əvvəl podratçı şirkəti əlavə edin.");go("contractors");return;}
  openModal("Podratçıya material təhvil ver",select("Layihə","project_id",projectOptions(),true,pid)+
    select("Podratçı şirkət","contractor_id",state.contractors.map(c=>[c.id,c.name]))+
    '<div id="issue-request">'+issueRequestSelect(pid,rid)+'</div>'+
    '<div class="notice">Yalnız layihədə faktiki mövcud materiallar seçilir. Bağlı tələbnamə varsa seçin; verilən material həmin tələbə hesablanacaq.</div>'+
    '<div class="line-list" id="issue-lines">'+issueLine(pid,rid)+'</div>'+button("Material əlavə et","issue.line.add","plus","outline")+
    field("Təhvil alan şəxs","receiver","text","",false)+field("Təhvil sənədi","reference","text","",false)+textArea(),async (values,form)=>{
      const lines=[...form.querySelectorAll("#issue-lines .line-input")].map(r=>({material_id:r.querySelector("[name=material_id]").value,quantity:r.querySelector("[name=quantity]").value}));
      const result=await perform("contractor.issue",{...values,lines});section="contractors";selectedIssue=result.id;return result;
    },"Təhvili təsdiqlə");
}
function contractorReturnForm(i){
  const lines=i.lines.filter(l=>l.quantity>l.returned);
  openModal("Podratçıdan material qaytarılması · "+issueCode(i.id),'<div class="notice">'+esc(i.contractor_name+" → "+i.project_name)+"</div>"+lines.map(l=>field(l.material_name+" · "+l.unit+" (maks. "+n(l.quantity-l.returned)+")","line_"+l.id,"number","0",true,'min="0" max="'+(l.quantity-l.returned)/1000+'" step="0.001"')).join("")+field("Qaytarılma sənədi","reference","text","",false)+textArea(),async v=>{
    const selected=lines.map(l=>({line_id:l.id,quantity:v["line_"+l.id]})).filter(l=>Number(l.quantity)>0);
    return perform("contractor.return",{issue_id:i.id,lines:selected,reference:v.reference,note:v.note});
  },"Qəbulu təsdiqlə");
}
const REQUEST_PAGE_SIZE=50, REQUEST_MAX_LINES=200;
const requestSearchKey = value => String(value??"").toLocaleLowerCase("az").normalize("NFD").replace(/\p{M}/gu,"").replace(/ı/g,"i").replace(/ə/g,"e");
let requestDraft;
function newRequestDraft(pid){
  const materials=materialsFor(pid).map(m=>({...m,searchKey:requestSearchKey([m.name,m.code,m.category].join(" "))})).sort((a,b)=>a.name.localeCompare(b.name,"az",{numeric:true})||a.code.localeCompare(b.code,"az",{numeric:true})||a.id-b.id);
  return {project_id:String(pid),materials,selected:new Map(),category:"",query:"",page:0,selectedOnly:false};
}
function requestPickerRows(draft=requestDraft){
  const terms=requestSearchKey(draft.query).trim().split(/\s+/).filter(Boolean);
  return draft.materials.filter(m=>draft.selectedOnly?draft.selected.has(m.id):(!draft.category||m.category===draft.category)&&terms.every(term=>m.searchKey.includes(term)));
}
function requestPickerResults(draft=requestDraft){
  const rows=requestPickerRows(draft),pages=Math.max(1,Math.ceil(rows.length/REQUEST_PAGE_SIZE));
  draft.page=Math.max(0,Math.min(draft.page,pages-1));
  const start=draft.page*REQUEST_PAGE_SIZE;
  const visible=rows.slice(start,start+REQUEST_PAGE_SIZE);
  const markup=visible.map(m=>{
    const selected=draft.selected.has(m.id),label=esc(m.name+" · "+m.code);
    return '<tr'+(selected?' class="selected"':'')+'><td class="num"><input type="checkbox" data-request-check="'+m.id+'" aria-label="'+label+' seç" '+(selected?'checked':'')+'></td><td><strong>'+esc(m.name)+'</strong><small>'+esc(m.code)+(m.category?' · '+esc(m.category):'')+'</small></td><td>'+esc(m.unit)+'</td><td class="num">'+esc(n(balance(m.id,Number(draft.project_id))))+'</td><td><input data-request-qty="'+m.id+'" type="number" aria-label="'+label+' miqdarı" placeholder="0" min="0.001" max="1000000000" step="0.001" value="'+esc(draft.selected.get(m.id)??"")+'" '+(selected?'':'disabled')+'></td></tr>';
  }).join("");
  const message=!draft.project_id?"Əvvəl layihəni seçin.":!draft.materials.length?"Bu layihənin kataloqunda material yoxdur.":draft.selectedOnly?"Hələ material seçilməyib.":"Axtarışa uyğun material tapılmadı.";
  return (visible.length?'<div class="request-result-scroll"><table><thead><tr><th class="num" scope="col">Seç</th><th scope="col">Material</th><th scope="col">Vahid</th><th class="num" scope="col">Qalıq</th><th scope="col">Miqdar</th></tr></thead><tbody>'+markup+'</tbody></table></div>':empty(message))+
    '<div class="request-pager"><span aria-live="polite">'+(rows.length?(start+1)+'–'+(start+visible.length)+' / '+rows.length+' material':"0 material")+'</span><div class="actions"><button type="button" class="btn small" data-request-page="-1" '+(draft.page===0?'disabled':'')+'>Əvvəlki</button><span>'+(draft.page+1)+' / '+pages+'</span><button type="button" class="btn small" data-request-page="1" '+(draft.page===pages-1?'disabled':'')+'>Sonrakı</button></div></div>';
}
function requestPickerMarkup(draft=requestDraft){
  const categories=[...new Set(draft.materials.map(m=>m.category).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"az"));
  return '<div class="request-picker-filters"><label class="field">Kateqoriya<select data-request-category><option value="">Hamısı</option>'+categories.map(c=>'<option value="'+esc(c)+'" '+(c===draft.category?'selected':'')+'>'+esc(c)+'</option>').join("")+'</select></label><label class="field">Material axtarışı<span class="request-search">'+icon("search")+'<input type="search" data-request-search placeholder="Material adı və ya kodu" value="'+esc(draft.query)+'" autocomplete="off"></span></label></div>'+
    '<div class="request-selection"><div class="request-view-tabs"><button type="button" data-request-view="all" class="btn small primary" aria-pressed="true">Hamısı</button><button type="button" data-request-view="selected" class="btn small" aria-pressed="false">Seçilənlər (0)</button></div><span data-request-count aria-live="polite">0 / '+REQUEST_MAX_LINES+' seçilib</span></div><div id="request-picker-results">'+requestPickerResults(draft)+'</div>';
}
function refreshRequestPicker(renderRows=true){
  const picker=content.querySelector("#request-picker");
  if(!picker)return;
  if(renderRows)picker.querySelector("#request-picker-results").innerHTML=requestPickerResults();
  picker.querySelector("[data-request-count]").textContent=requestDraft.selected.size+" / "+REQUEST_MAX_LINES+" seçilib";
  const all=picker.querySelector('[data-request-view="all"]'),selected=picker.querySelector('[data-request-view="selected"]');
  selected.textContent="Seçilənlər ("+requestDraft.selected.size+")";
  for(const [el,active] of [[all,!requestDraft.selectedOnly],[selected,requestDraft.selectedOnly]]){
    el.setAttribute("aria-pressed",String(active));el.classList.toggle("primary",active);
  }
  picker.querySelector("[data-request-category]").disabled=requestDraft.selectedOnly;
  picker.querySelector("[data-request-search]").disabled=requestDraft.selectedOnly;
}
function requestSelect(id,checked,draft=requestDraft){
  if(!draft.materials.some(m=>m.id===id))return false;
  if(!checked){draft.selected.delete(id);return true;}
  if(draft.selected.has(id))return true;
  if(draft.selected.size>=REQUEST_MAX_LINES)return false;
  draft.selected.set(id,"");return true;
}
function requestPayload(draft=requestDraft){
  if(!draft.project_id)throw new Error("Layihəni seçin.");
  if(!draft.selected.size)throw new Error("Ən azı bir material seçin.");
  return [...draft.selected].map(([id,quantity])=>{
    const m=draft.materials.find(m=>m.id===id),amount=Number(quantity);
    if(!m||!Number.isFinite(amount)||amount<=0||amount>1e9||!/^(?:\d+(?:\.\d{0,3})?|\.\d{1,3})$/.test(quantity))
      throw new Error((m?.name??"Material")+": düzgün miqdar daxil edin (maksimum 3 onluq rəqəm).");
    return {material_id:id,quantity};
  });
}
function requestForm() {
  if(!projects().length||!state.materials.length){toast("Əvvəl layihə və material əlavə edin.");return;}
  requestDraft=newRequestDraft(selectedProject());
  openModal("Yeni tələbnamə",select("Layihə","project_id",projectOptions(),true,selectedProject())+'<div class="notice">Çatışmayan materiallar avtomatik olaraq təchizatçının panelində görünəcək.</div><div id="request-picker" class="request-picker">'+requestPickerMarkup()+'</div>'+textArea(),async values=>{
    if(String(values.project_id)!==requestDraft.project_id)throw new Error("Layihəni yenidən seçin.");
    const lines=requestPayload();
    const result=await perform("request.add",{project_id:values.project_id,note:values.note,lines});section="requests";selectedRequest=result.id;search="";onlyShort=false;return result;
  },"Tələbnaməni göndər");
}
function receiveForm(sh) {
  const lines=sh.lines.filter(l=>l.received<l.quantity);
  openModal("Faktiki material qəbulu · "+shipmentCode(sh.id),'<div class="notice">Yalnız faktiki alınan miqdarı daxil edin. Qəbul edilməyən qalıq yolda qalacaq.</div>'+lines.map(l=>{
    const remaining=l.quantity-l.received;
    return field(l.material_name+" · "+l.unit+" (maks. "+n(remaining)+")","line_"+l.id,"number",String(remaining/1000),true,'min="0" max="'+(remaining/1000)+'" step="0.001"');
  }).join("")+textArea(),async values=>{
    const selected=lines.map(l=>({line_id:l.id,quantity:values["line_"+l.id]})).filter(l=>Number(l.quantity)>0);
    return perform("shipment.receive",{shipment_id:sh.id,lines:selected,note:values.note});
  },"Qəbulu təsdiqlə");
}
function downloadCsv(filename,records) {
  const sanitize=v=>{let s=String(v??"");if(/^[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';};
  const blob=new Blob(["\ufeff"+records.map(r=>r.map(sanitize).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"});
  const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function userForm() {
  openModal("İstifadəçi əlavə et",field("Ad soyad","name")+field("İstifadəçi adı","username")+field("Şifrə (ən az 12 simvol)","password","password","",true,'minlength="12" autocomplete="new-password"')+select("Vəzifə","role",Object.entries(state.assignable_roles)),async values=>perform("user.add",values));
}
document.addEventListener("change",e=>{
  if(section==="purchase-report"&&e.target.matches("[data-report-filter]")){
    const key=e.target.dataset.reportFilter;purchaseReportFilters[key]=e.target.value;
    refreshPurchaseReport(key==="project"||key==="category");return;
  }
  if(e.target.id==="stock-location"){stockLocation=Number(e.target.value);render();}
  if(e.target.name==="request_id"&&dialog.open&&content.querySelector("#issue-lines")){
    content.querySelector("#issue-lines").innerHTML=issueLine(content.querySelector('[name="project_id"]').value,e.target.value);
  }
  if(e.target.name==="project_id"&&dialog.open){
    const issueLines=content.querySelector("#issue-lines"),picker=content.querySelector("#request-picker");
    if(issueLines){issueLines.innerHTML=issueLine(e.target.value);content.querySelector("#issue-request").innerHTML=issueRequestSelect(e.target.value);}
    if(picker&&requestDraft.project_id!==e.target.value){
      if(requestDraft.selected.size&&!window.confirm("Layihəni dəyişdikdə seçilmiş materiallar silinəcək. Davam edək?")){e.target.value=requestDraft.project_id;return;}
      requestDraft=newRequestDraft(e.target.value);picker.innerHTML=requestPickerMarkup();
    }
  }
});
content.addEventListener("change",e=>{
  if(e.target.matches("[data-request-category]")){
    requestDraft.category=e.target.value;requestDraft.page=0;refreshRequestPicker();
  }
  if(e.target.matches("[data-request-check]")){
    const id=Number(e.target.dataset.requestCheck);
    if(!requestSelect(id,e.target.checked)){e.target.checked=false;toast("Bir tələbnamədə maksimum "+REQUEST_MAX_LINES+" material seçilə bilər.");return;}
    const checked=e.target.checked;
    if(requestDraft.selectedOnly&&!checked){
      refreshRequestPicker();content.querySelector('[data-request-view="selected"]').focus();
    }else{
      const qty=content.querySelector('[data-request-qty="'+id+'"]');
      qty.disabled=!checked;
      if(!checked)qty.value="";
      e.target.closest("tr").classList.toggle("selected",checked);
      refreshRequestPicker(false);
      if(checked)qty.focus();
    }
  }
  if(e.target.matches("[data-supply-all],[data-supply-mobile-all]"))for(const check of content.querySelectorAll("[data-supply-check]"))check.checked=e.target.checked;
  if(e.target.matches("[data-supply-check],[data-supply-all],[data-supply-mobile-all]"))refreshSupplySelection();
});
content.addEventListener("input",e=>{
  if(e.target.matches("[data-request-search]")){
    requestDraft.query=e.target.value;requestDraft.page=0;refreshRequestPicker();
  }
  if(e.target.matches("[data-request-qty]")){
    const id=Number(e.target.dataset.requestQty);
    if(requestDraft.selected.has(id))requestDraft.selected.set(id,e.target.value);
  }
  if(e.target.matches("[data-supply-qty],[data-supply-price]"))refreshSupplySelection();
});
content.addEventListener("keydown",e=>{
  if(e.key==="Enter"&&e.target.matches("[data-request-search]"))e.preventDefault();
});
content.addEventListener("click",e=>{
  const supplierAdd=e.target.closest("button[data-supply-add]");
  if(supplierAdd){addSupplySeller(Number(supplierAdd.dataset.supplyAdd));return;}
  const supplierRemove=e.target.closest("button[data-supply-remove]");
  if(supplierRemove){removeSupplySeller(supplierRemove);return;}
  const categoryToggle=e.target.closest("button[data-category-toggle]");
  if(categoryToggle){toggleMaterialCategory(categoryToggle);return;}
  const target=e.target.closest("button[data-request-page],button[data-request-view]");
  if(!target||!content.querySelector("#request-picker"))return;
  if(target.dataset.requestView){requestDraft.selectedOnly=target.dataset.requestView==="selected";requestDraft.page=0;}
  else requestDraft.page+=Number(target.dataset.requestPage);
  refreshRequestPicker();
});
app.addEventListener("input",e=>{
  if(section==="purchase-report"&&e.target.matches("[data-report-search]")){
    purchaseReportFilters.query=e.target.value;purchaseReportFilters.material="";refreshPurchaseReport(true);return;
  }
  if(!e.target.matches("[data-search]"))return;
  search=e.target.value;document.querySelector("#page").innerHTML=pageHtml();
  const input=document.querySelector("[data-search]");if(input){input.focus();input.setSelectionRange(search.length,search.length);}
});
modalForm.addEventListener("submit",async e=>{
  e.preventDefault();if(busy)return;
  busy=true;const submit=modalForm.querySelector('button[type="submit"]');submit.disabled=true;
  try{
    const values=Object.fromEntries(new FormData(modalForm));await modalSubmit(values,modalForm);dialog.close();toast("Əməliyyat uğurla tamamlandı.");await reload();
  }catch(err){if(err.status===401)login(err.message);else if(dialog.open)document.querySelector("#modal-error").textContent=err.message;else toast(err.message);}
  finally{busy=false;submit.disabled=false;}
});
document.addEventListener("click",async e=>{
  const target=e.target.closest("button[data-action],button[data-section]");if(!target||!state)return;
  if(target.dataset.section){go(target.dataset.section);return;}
  const [action,id]=target.dataset.action.split(":");
  try{
    if(action==="menu"){document.querySelector("#sidebar").classList.toggle("open");return;}
    if(action==="logout"){await api("/api/logout",{});login();return;}
    if(action==="refresh"){await reload();return;}
    if(action==="modal.close"){if(!busy)dialog.close();return;}
    if(action==="show.materials"){stockLocation=projects()[0]?.id??null;go("materials");return;}
    if(action==="show.stock"){go("stock");return;}
    if(action==="show.contractors"){go("contractors");return;}
    if(action==="contractor.open"){go("contractors",Number(id));return;}
    if(action==="contractor.pdf"&&contractorVisible()){await downloadContractorPdf(Number(id));return;}
    if(action==="contractor.add"){addForm(action,"Podratçı şirkət əlavə et",field("Şirkətin adı","name")+field("Əlaqələndirici şəxs","contact","text","",false)+field("Telefon","phone","tel","",false)+textArea());return;}
    if(action==="contractor.issue"){contractorIssueForm();return;}
    if(action==="contractor.issue.request"){const req=state.requests.find(r=>r.id===Number(id));contractorIssueForm(req.project_id,req.id);return;}
    if(action==="contractor.return"){contractorReturnForm(state.contractor_issues.find(i=>i.id===Number(id)));return;}
    if(action==="issue.line.add"){const list=content.querySelector("#issue-lines");if(list.children.length<200)list.insertAdjacentHTML("beforeend",issueLine(content.querySelector('[name="project_id"]').value,content.querySelector('[name="request_id"]').value));return;}
    if(action==="issue.line.remove"){if(content.querySelector("#issue-lines").children.length>1)target.closest(".line-input").remove();return;}
    if(action==="show.requests"){go("requests");return;}
    if(action==="request.filter"&&section==="requests"&&!selectedRequest&&requestListFilters.some(([key])=>key===id)){
      requestListFilter=id;render();document.querySelector('[data-action="request.filter:'+id+'"]')?.focus();return;
    }
    if(action==="show.expected"&&supplyVisible()){go("supply");return;}
    if(action==="show.shipments"){go("shipments");return;}
    if(action==="shipment.open"){go("shipments",Number(id));return;}
    if(action==="shipment.receive"){receiveForm(state.shipments.find(s=>s.id===Number(id)));return;}
    if(action==="shipment.report"){
      openModal("Miqdar fərqi bildir",'<div class="notice">Qəbul edilməyən material avtomatik qalığa yazılmayacaq.</div><label class="field">Fərq / problem<textarea name="note" maxlength="500" required></textarea></label>',async v=>perform(action,{shipment_id:Number(id),note:v.note}),"Fərqi bildir");return;
    }
    if(action==="request.open"){go("requests",Number(id));return;}
    if(action==="request.supply"){const req=state.requests.find(r=>r.id===Number(id));if(req)supplyForm(req);return;}
    if(action==="purchase.report"&&supplyVisible()){purchaseReportFilters=newPurchaseReportFilters();go("purchase-report");return;}
    if(action==="purchase.report.back"&&supplyVisible()){go("supply");return;}
    if(action==="purchase.report.reset"&&supplyVisible()){purchaseReportFilters=newPurchaseReportFilters();render();return;}
    if(["purchase.report.print","purchase.report.excel","purchase.report.pdf"].includes(action)&&supplyVisible()){
      const orders=filteredPurchaseOrders();
      if(!orders.length){toast("Hesabat üçün uyğun satınalma yoxdur.");return;}
      if(action==="purchase.report.print"){window.print();return;}
      await exportPurchaseReport(orders,action==="purchase.report.pdf");return;
    }
    if(["document.request","document.batch","document.order"].includes(action)&&supplyVisible()){openDocument(action.split(".")[1],Number(id));return;}
    if(action==="document.back"&&documentView){go(documentView.backSection,documentView.backRequest);return;}
    if(action==="document.print"&&supplyVisible()&&section==="document"){window.print();return;}
    if(action==="document.pdf"&&supplyVisible()&&section==="document"&&documentView&&documentView.kind!=="request"){await downloadDispatchPdf(documentView.kind,documentView.id);return;}
    if(["purchase.pdf.batch","purchase.pdf.order"].includes(action)&&supplyVisible()){await downloadDispatchPdf(action.split(".")[2],Number(id));return;}
    if(action==="document.excel"&&supplyVisible()&&section==="document"&&documentView&&documentView.kind!=="request"){await exportDispatchDocument(documentView);return;}
    if(action==="request.excel"&&supplyVisible()){
      const response=await fetch("/api/request-export?request_id="+encodeURIComponent(id));
      if(!response.ok){const data=await response.json();const err=new Error(data.error||"Excel ixracı alınmadı.");err.status=response.status;throw err;}
      const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");
      a.href=url;a.download=code(Number(id))+".xlsx";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);return;
    }
    if(action==="project.stock"){stockLocation=Number(id);go("stock");return;}
    if(action==="project.catalog"){stockLocation=Number(id);go("materials");return;}
    if(action==="filter.all"||action==="filter.short"){onlyShort=action==="filter.short";render();return;}
    if(action==="material.add"||action==="material.assign"){materialForm(action==="material.assign");return;}
    if(action==="material.plan"){const [pid,mid]=id.split(",").map(Number);materialPlanForm(pid,mid);return;}
    if(action==="material.minimum"){const m=material(id);openModal("Minimum qalıq həddi · "+m.name,field("Minimum qalıq həddi","minimum","number",String(m.minimum/1000),true,'min="0" max="1000000000" step="0.001"'),async v=>perform(action,{...v,material_id:m.id}));return;}
    if(action==="import"){importForm();return;}
    if(action==="template"){downloadCsv("materiallar-sablon.csv",[["code","name","category","unit","planned_quantity","minimum"],["MAT-001","Sement","Tikinti","kisə","5000","20"]]);return;}
    if(action==="project.add"){if(!allowed("admin"))return;addForm(action,"Yeni layihə",field("Layihə adı","name")+field("Ünvan","address","text","",false));return;}
    if(action==="request.add"){requestForm();return;}
    if(action==="request.complete"){
      openModal("Tələbnaməni tamamla",'<div class="notice">Materialların layihədə mövcud və ya bu tələbnamə üzrə podratçıya təhvil verilmiş olduğunu təsdiqləyin. Faktiki istifadə ayrıca qeyd edilir.</div>',async()=>perform(action,{request_id:Number(id)}),"Təsdiqlə");return;
    }
    if(action==="request.convert"){
      openModal("Qalan ehtiyacı layihəyə keçir",'<div class="notice">Göndərilməmiş miqdar yeni layihə tələbnaməsinə keçiriləcək. Köhnə göndəriş və qəbul tarixçəsi saxlanılacaq.</div>',async()=>{
        const r=await perform(action,{request_id:Number(id)});selectedRequest=r.id;
      },"Keçir");return;
    }
    if(action==="purchase.add"){
      if(!purchaser()||!ensureProjects())return;
      const [pid,mid]=id?id.split(",").map(Number):["",""];
      const shortage=(state.shortages||[]).find(s=>s.material_id===mid&&s.project_id===pid);
      openModal("Tələbnaməsiz satınalma",'<div class="notice">Tələbnaməyə cavab verirsinizsə, həmin tələbnaməni açıb materialları seçin.</div>'+select("Layihə","project_id",projectOptions(),true,pid||selectedProject())+select("Material","material_id",matOptions(),true,mid)+quantityField("quantity",shortage?String(shortage.to_order/1000):"")+priceField()+select("Vəziyyət","send_status",[["ordered","Sifariş edilib"],["shipped","Alınıb və yoldadır"]],true,"ordered")+field("Satıcı","supplier","text","",false)+field("Gözlənilən çatdırılma","expected_date","date","",false)+field("Sifariş / faktura nömrəsi","reference","text","",false)+textArea(),async v=>{const result=await perform(action,{...v,send_now:v.send_status==="shipped"});if(v.send_status==="shipped"&&result.id)openDocument("order",result.id,false);return result;});return;
    }
    if(action==="purchase.dispatch"){
      if(!purchaser())return;
      const o=state.purchase_orders.find(p=>p.id===Number(id));
      if(!o||!isOpenPurchase(o)||o.dispatched_at)return;
      openModal("Materialı yola sal · "+purchaseCode(o.id),'<div class="notice">'+esc(o.project_name+" · "+o.material_name+" · "+n(o.quantity-o.received)+" "+o.unit)+' — anbar müdirinə yolda olduğu bildiriləcək.</div>'+(o.unit_price==null?priceField():"")+field("Gözlənilən çatdırılma","expected_date","date",o.expected_date||"",false),async v=>{const result=await perform(action,{...v,purchase_id:o.id});openDocument("order",o.id,false);return result;},"Anbar müdirinə göndər");return;
    }
    if(action==="purchase.receive.batch"){if(warehouse())receiveBatchForm(Number(id));return;}
    if(action==="purchase.receive"){
      const o=state.purchase_orders.find(p=>p.id===Number(id)),remaining=(o.quantity-o.received)/1000;
      if(!canReceivePurchase(o)||!ensureProjects())return;
      openModal("Materialı qəbul et · "+purchaseCode(o.id),'<div class="notice">'+esc((o.project_name?o.project_name+" · ":"")+o.material_name+" · "+(o.request_id?code(o.request_id)+" · ":"")+n(o.quantity-o.received)+" "+o.unit)+'<br>Yalnız faktiki gələn miqdarı daxil edin.</div>'+(!o.project_id?select("Qəbul edən layihə","project_id",projectOptions(),true,selectedProject()):"")+quantityField("quantity","",remaining)+field("Təhvil sənədinin nömrəsi (istəyə görə)","reference","text","",false)+textArea(),async v=>perform(action,{...v,purchase_id:o.id}),"Qəbulu təsdiqlə");return;
    }
    if(action==="purchase.cancel"){
      openModal("Satınalma sifarişini ləğv et",'<div class="notice">Qalan miqdar ləğv ediləcək. Əvvəllər qəbul edilmiş material anbar qalığında saxlanılır.</div>',async()=>perform(action,{purchase_id:Number(id)}),"Ləğv et");return;
    }
    if(action==="receipt"){if(!manualReceipt()||!ensureProjects())return;addForm(action,"Layihəyə mədaxil",'<div class="notice">Satınalma sifarişinə bağlı malları Təchizat bölməsindən qəbul edin.</div>'+select("Layihə","project_id",projectOptions(),true,selectedProject())+select("Material","material_id",matOptions())+quantityField()+field("Təchizatçı / sənəd nömrəsi","reference")+textArea());return;}
    if(action==="transfer"||action==="consumption"){
      if(!ensureProjects())return;
      addForm(action,action==="transfer"?"Layihələrarası transfer":"Layihədə material istifadəsi",(action==="transfer"?'<div class="notice">Qəbul edən tərəf təsdiq edənədək material yolda qalır.</div>':"")+select("Mənbə","source_id",action==="transfer"?state.locations.map(l=>[l.id,locationLabel(l)]):projectOptions(),true,stockLocation??"")+(action==="transfer"?select("Qəbul edən layihə","destination_id",projectOptions()):"")+select("Material","material_id",matOptions())+quantityField()+field("Sənəd nömrəsi","reference","text","",false)+textArea());return;
    }
    if(action==="user.add"){userForm();return;}
    if(action==="user.role"){
      const u=state.users.find(x=>x.id===Number(id));
      openModal("Vəzifəni dəyiş · "+u.name,'<div class="notice">Vəzifə dəyişdikdə həmin istifadəçi yenidən daxil olmalıdır.</div>'+select("Yeni vəzifə","role",Object.entries(state.assignable_roles),true,u.role),async values=>perform("user.role",{user_id:u.id,role:values.role}));return;
    }
    if(action.startsWith("export.")&&!reportsVisible())return;
    if(action==="export.contractors"){downloadCsv("podratci-tehvilleri.csv",[["Təhvil","Layihə","Podratçı","Material","Kod","Vahid","Verilib","Qaytarılıb","Xalis verilən","Təhvil alan","Tarix"],...(state.contractor_issues||[]).flatMap(i=>i.lines.map(l=>[issueCode(i.id),i.project_name,i.contractor_name,l.material_name,l.code,l.unit,l.quantity/1000,l.returned/1000,(l.quantity-l.returned)/1000,i.receiver,date(i.created_at)]))]);return;}
    if(action==="export.stock"){downloadCsv("layihe-qaliqlari.csv",[["Layihə","Kod","Material","Vahid","Qalıq"],...state.locations.flatMap(l=>stockedMaterials(l.id).map(m=>[locationLabel(l),m.code,m.name,m.unit,balance(m.id,l.id)/1000]))]);return;}
    if(action==="export.moves"){downloadCsv("anbar-hereketleri.csv",[["Tarix","Əməliyyat","Material","Kod","Miqdar","Vahid","Haradan","Haraya","Məsul","Sənəd"],...state.movements.map(m=>[date(m.created_at),moveLabel(m),m.material_name,m.code,m.quantity/1000,m.unit,moveSource(m),moveDestination(m),m.actor,m.reference])]);return;}
    if(action==="export.transit"){downloadCsv("yolda-qalan-materiallar.csv",[["Göndəriş","Material","Kod","Haradan","Haraya","Yolda","Vahid"],...(state.shipments||[]).flatMap(sh=>sh.lines.filter(l=>l.quantity>l.received).map(l=>[shipmentCode(sh.id),l.material_name,l.code,sh.source,sh.destination,(l.quantity-l.received)/1000,l.unit]))]);return;}
  }catch(err){if(err.status===401)login(err.message);else toast(err.message);}
});
dialog.addEventListener("cancel",e=>{if(busy)e.preventDefault();});
reload().catch(err=>login(err.status!==401?err.message:""));
setInterval(async ()=>{
  if(!state||busy||dialog.open||document.visibilityState!=="visible"||document.activeElement?.matches("input,textarea,select"))return;
  try{
    const old=JSON.stringify(state),next=await api("/api/state");
    if(!busy&&!dialog.open&&state&&JSON.stringify(next)!==old){state=next;render();}
  }catch(err){if(err.status===401)login(err.message);}
},20000);
