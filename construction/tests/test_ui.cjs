"use strict";
const vm=require("node:vm"), fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const els={};
const element=key=>els[key]??=({innerHTML:"",open:false,addEventListener(){},showModal(){this.open=true;},close(){this.open=false;}});
const ctx=vm.createContext({document:{querySelector:element,addEventListener(){}},fetch:()=>new Promise(()=>{}),setInterval(){},console});
vm.runInContext(fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8"),ctx);
ctx.sample={
 user:{id:2,name:"Warehouse",username:"warehouse",role:"warehouse_manager",project_id:null,csrf:"test"},
 roles:{engineer:"Sahə mühəndisi (köhnə rol)",warehouse_manager:"Anbar müdiri",admin:"Super Admin",procurement:"Təchizatçı"},
 assignable_roles:{admin:"Super Admin",warehouse_manager:"Anbar müdiri",procurement:"Təchizatçı"},
 locations:[{id:1,name:"A layihəsi",kind:"project"},{id:2,name:"B layihəsi",kind:"project"}],
 stocks:[{location_id:1,material_id:1,quantity:40000},{location_id:2,material_id:2,quantity:80000}],
 project_materials:[{project_id:1,material_id:1},{project_id:1,material_id:3},{project_id:2,material_id:2}],
 materials:[{id:1,name:"Sement",code:"MAT-001",unit:"kisə",category:"Tikinti",minimum:0},{id:2,name:"Kabel",code:"MAT-002",unit:"m",minimum:0},{id:3,name:"Rozetka",code:"MAT-003",unit:"ədəd",minimum:0}],
 requests:[{id:1,project_id:1,project_name:"A layihəsi",mode:"project",status:"approved",creator:"Warehouse",created_at:"2026-01-01T10:00:00Z",lines:[{id:1,material_id:1,quantity:100000,delivered:0,received:0,ready:40000}]}],
 contractors:[{id:1,name:"Podratçı A",contact:"Ad",phone:"123"}],
 contractor_issues:[{id:1,project_id:1,project_name:"A layihəsi",contractor_id:1,contractor_name:"Podratçı A",request_id:1,receiver:"Məsul",creator:"Warehouse",created_at:"2026-01-01T11:00:00Z",reference:"TEST",lines:[{id:1,material_id:1,material_name:"Sement",code:"MAT-001",unit:"kisə",quantity:20000,returned:5000}],history:[]}],
 movements:[],purchase_orders:[
   {id:1,project_id:1,project_name:"A layihəsi",material_id:1,material_name:"Sement",code:"MAT-001",unit:"kisə",quantity:60000,received:10000,status:"partial",supplier:"Təchizatçı A",reference:"P-01",created_at:"2026-01-01T10:00:00Z"},
   {id:2,project_id:2,project_name:"B layihəsi",material_id:2,material_name:"Kabel",code:"MAT-002",unit:"m",quantity:40000,received:40000,status:"completed",supplier:"Təchizatçı B",reference:"P-02",created_at:"2026-01-01T10:00:00Z"}
 ],shortages:[{project_id:1,project_name:"A layihəsi",material_id:1,material_name:"Sement",code:"MAT-001",unit:"kisə",required:100000,stock:40000,shortage:60000,ordered:0,in_transit:60000,to_order:0,request_count:1}],users:[],
 shipments:[{id:1,source_id:2,destination_id:1,source:"B layihəsi",destination:"A layihəsi",destination_kind:"project",dispatcher:"Warehouse",status:"partial",request_id:null,dispatched_at:"2026-01-01T11:00:00Z",reference:"",note:"",reported:false,lines:[{id:1,material_id:1,material_name:"Sement",code:"MAT-001",unit:"kisə",quantity:100000,received:40000}],events:[{kind:"receipt",actor:"Warehouse",note:"Test",created_at:"2026-01-01T12:00:00Z",details:[{material_id:1,quantity:40000}]}]}]
};
const run=js=>vm.runInContext(js,ctx);
const sidebar=()=>els["#app"].innerHTML.split("</aside>")[0];
const sidebarKeys=()=>[...sidebar().matchAll(/data-section="([^"]+)"/g)].map(m=>m[1]);
const managerKeys=["overview","materials","projects","requests","contractors"];
run('state=sample;stockLocation=1;go("materials")');
assert.deepEqual(sidebarKeys(),managerKeys);
assert.match(els["#app"].innerHTML,/Sement/);
assert.doesNotMatch(els["#app"].innerHTML,/Kabel/);
assert.match(els["#app"].innerHTML,/Rozetka/);
assert.doesNotMatch(els["#app"].innerHTML,/Faktiki stokda/);
run('go("stock")');
assert.deepEqual(sidebarKeys(),managerKeys);
assert.match(sidebar(),/class="active" data-section="projects"/);
assert.match(els["#app"].innerHTML,/class="section-nav"/);
assert.match(els["#app"].innerHTML,/class="active" data-section="stock"/);
assert.match(els["#app"].innerHTML,/data-section="shipments"/);
assert.match(els["#app"].innerHTML,/data-section="movements"/);
assert.match(els["#app"].innerHTML,/data-action="receipt"/);
assert.match(els["#app"].innerHTML,/data-action="transfer"/);
assert.match(els["#app"].innerHTML,/Sement/);
assert.doesNotMatch(els["#app"].innerHTML,/Rozetka/);
assert.match(els["#app"].innerHTML,/Faktiki stokda/);
assert.match(els["#app"].innerHTML,/A layihəsi/);
assert.match(els["#app"].innerHTML,/B layihəsi/);
assert.doesNotMatch(els["#app"].innerHTML,/Mərkəzi anbar/);
run('go("projects")');
assert.doesNotMatch(els["#app"].innerHTML,/data-action="project.add"/);
run('go("movements")');
assert.match(sidebar(),/class="active" data-section="projects"/);
assert.match(els["#app"].innerHTML,/data-action="consumption"/);
run('go("reports")');
assert.match(sidebar(),/class="active" data-section="overview"/);
assert.doesNotMatch(els["#app"].innerHTML,/data-action="export\./);
assert.match(els["#app"].innerHTML,/data-action="show.expected"/);
assert.match(els["#app"].innerHTML,/purchase.receive:1/);
run('go("supply")');
assert.match(sidebar(),/class="active" data-section="requests"/);
assert.match(els["#app"].innerHTML,/class="active" data-section="supply"/);
assert.match(els["#app"].innerHTML,/Gözlənilən mallar/);
assert.match(els["#app"].innerHTML,/purchase.receive:1/);
assert.doesNotMatch(els["#app"].innerHTML,/purchase.receive:2|purchase.add|purchase.cancel/);
assert.match(els["#app"].innerHTML,/Bağlanmış sifarişlər/);
assert.match(els["#app"].innerHTML,/TS-00002/);
run('search="Sement"');
assert.match(run('pageHtml()'),/section-nav/);
assert.doesNotMatch(run('pageHtml()'),/TS-00002/);
run('stockLocation=2;go("materials")');
assert.match(els["#app"].innerHTML,/Kabel/);
assert.doesNotMatch(els["#app"].innerHTML,/Sement/);
run('materialForm()');
assert.match(els["#modal-content"].innerHTML,/name="project_id" required/);
assert.match(els["#modal-content"].innerHTML,/value="2" selected/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/name="stock"/);
assert.match(els["#modal-content"].innerHTML,/avtomatik yaradıla bilər/);
run('materialForm(true)');
assert.match(els["#modal-content"].innerHTML,/name="material_id"/);
run('importForm()');
assert.match(els["#modal-content"].innerHTML,/name="project_id" required/);
assert.match(els["#modal-content"].innerHTML,/value="2" selected/);
run('stockLocation=1;requestForm()');
assert.match(els["#modal-content"].innerHTML,/Tələbnaməni göndər/);
assert.match(els["#modal-content"].innerHTML,/Rozetka/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/Kabel/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/name="contractor_id"/);
run('contractorIssueForm(1,1)');
assert.match(els["#modal-content"].innerHTML,/name="contractor_id" required/);
assert.match(els["#modal-content"].innerHTML,/Sement/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/Rozetka/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/Kabel/);
run('go("contractors")');
assert.match(els["#app"].innerHTML,/Podratçı A/);
assert.match(els["#app"].innerHTML,/PT-00001/);
run('go("contractors",1)');
assert.match(els["#app"].innerHTML,/Qismən qaytarılıb/);
assert.match(els["#app"].innerHTML,/contractor.return:1/);
run('contractorReturnForm(state.contractor_issues[0])');
assert.match(els["#modal-content"].innerHTML,/max="15"/);
run('go("requests",1)');
assert.match(els["#app"].innerHTML,/Layihə qalığı/);
assert.match(els["#app"].innerHTML,/Qismən hazır/);
assert.doesNotMatch(els["#app"].innerHTML,/request.complete:1/);
assert.doesNotMatch(els["#app"].innerHTML,/request.dispatch/);
run('state.requests[0].lines[0].ready=100000;go("requests",1)');
assert.match(els["#app"].innerHTML,/request.complete:1/);
run('go("shipments",1)');
assert.match(sidebar(),/class="active" data-section="projects"/);
assert.match(els["#app"].innerHTML,/shipment.receive:1/);
assert.match(els["#app"].innerHTML,/Sement · 40 kisə/);
run('receiveForm(state.shipments[0])');
assert.match(els["#modal-content"].innerHTML,/value="60"/);
run('state.user.role="procurement";go("supply")');
assert.match(els["#app"].innerHTML,/A layihəsi/);
assert.match(els["#app"].innerHTML,/Layihə qalığı/);
assert.doesNotMatch(els["#app"].innerHTML,/data-section="contractors"/);
assert.doesNotMatch(els["#app"].innerHTML,/data-section="reports"/);
assert.doesNotMatch(els["#app"].innerHTML,/purchase.receive:1/);
assert.match(els["#app"].innerHTML,/purchase.cancel:1/);
run('state.shortages[0].to_order=60000;go("supply")');
assert.match(els["#app"].innerHTML,/purchase.add:1,1/);
run('go("requests",1)');
assert.doesNotMatch(els["#app"].innerHTML,/request.complete:1/);
run('go("shipments",1)');
assert.doesNotMatch(els["#app"].innerHTML,/shipment.receive:1/);
run('state.user.role="admin";go("projects")');
assert.match(els["#app"].innerHTML,/data-action="project.add"/);
assert.match(sidebar(),/data-section="reports"/);
assert.match(sidebar(),/data-section="users"/);
assert.match(sidebar(),/data-section="stock"/);
assert.doesNotMatch(els["#app"].innerHTML,/section-nav/);
run('userForm()');
assert.match(els["#modal-content"].innerHTML,/value="warehouse_manager"/);
assert.match(els["#modal-content"].innerHTML,/value="procurement"/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/value="engineer"/);
console.log("UI smoke test passed: independent catalog, physical stock, project request, contractor handover and return, role controls.");
