"use strict";
// DOM-free rendering smoke test: exercises the same templates and role decisions.
const vm=require("node:vm"), fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const els={};
const element=key=>els[key]??=( {innerHTML:"",open:false,addEventListener(){},showModal(){this.open=true;},close(){this.open=false;}} );
const ctx=vm.createContext({document:{querySelector:element,addEventListener(){}},fetch:()=>new Promise(()=>{}),setInterval(){},console});
vm.runInContext(fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8"),ctx);
ctx.sample={
 user:{id:2,name:"Engineer A",username:"engineer",role:"engineer",project_id:2,csrf:"test"},
 roles:{engineer:"Sahə mühəndisi (köhnə rol)",warehouse_manager:"Anbar müdiri",admin:"Super Admin",procurement:"Təchizatçı"},
 assignable_roles:{admin:"Super Admin",warehouse_manager:"Anbar müdiri",procurement:"Təchizatçı"},
 locations:[{id:1,name:"Mərkəzi anbar",kind:"central"},{id:2,name:"A",kind:"project"}],
 stocks:[{location_id:2,material_id:1,quantity:40000}],
 materials:[{id:1,name:"Sement",code:"MAT-001",unit:"kisə",category:"Tikinti",minimum:0}],
 requests:[{id:1,project_id:2,project_name:"A",status:"partial",creator:"Engineer A",created_at:"2026-01-01T10:00:00Z",lines:[{id:1,material_id:1,quantity:100000,delivered:100000,received:40000}]}],
 movements:[],purchase_orders:[],shortages:[],users:[],
 shipments:[{id:1,source_id:1,destination_id:2,source:"Mərkəzi anbar",destination:"A",dispatcher:"Warehouse",status:"partial",request_id:1,dispatched_at:"2026-01-01T11:00:00Z",reference:"TL-00001",note:"",reported:false,lines:[{id:1,material_id:1,material_name:"Sement",code:"MAT-001",unit:"kisə",quantity:100000,received:40000}],events:[{kind:"receipt",actor:"Engineer A",note:"Test",created_at:"2026-01-01T12:00:00Z",details:[{material_id:1,quantity:40000}]}]}]
};
const run=js=>vm.runInContext(js,ctx);
run('state=sample;go("requests",1)');
assert.match(els["#app"].innerHTML,/Qəbul gözləyir/);
assert.match(els["#app"].innerHTML,/TT-00001/);
assert.doesNotMatch(els["#app"].innerHTML,/data-action="request.dispatch"/);
run('go("shipments",1)');
assert.match(els["#app"].innerHTML,/shipment.receive:1/);
assert.match(els["#app"].innerHTML,/shipment.report:1/);
assert.match(els["#app"].innerHTML,/Sement · 40 kisə/);
run('receiveForm(state.shipments[0])');
assert.match(els["#modal-content"].innerHTML,/value="60"/);
run('state.user.role="warehouse_manager";state.user.project_id=null;go("shipments",1)');
assert.match(els["#app"].innerHTML,/shipment.receive:1/);
run('go("requests")');
assert.match(els["#app"].innerHTML,/data-action="request.add"/);
run('go("projects")');
assert.match(els["#app"].innerHTML,/data-action="project.add"/);
run('go("materials")');
assert.match(els["#app"].innerHTML,/data-action="import"/);
run('userForm()');
assert.match(els["#modal-content"].innerHTML,/value="warehouse_manager"/);
assert.match(els["#modal-content"].innerHTML,/value="procurement"/);
assert.doesNotMatch(els["#modal-content"].innerHTML,/value="engineer"/);
run('state.user.role="procurement";go("requests")');
assert.doesNotMatch(els["#app"].innerHTML,/data-action="request.add"/);
run('go("shipments",1)');
assert.doesNotMatch(els["#app"].innerHTML,/shipment.receive:1/);
run('state.user.role="warehouse_manager"');
run('state.shipments[0].destination_id=1;go("shipments",1)');
assert.match(els["#app"].innerHTML,/shipment.receive:1/);
run('state.user.role="engineer";state.user.project_id=3;go("shipments",1)');
assert.doesNotMatch(els["#app"].innerHTML,/shipment.receive:1/);
console.log("UI rendering smoke test passed: shipment details, quantity, role buttons, receipt form.");
