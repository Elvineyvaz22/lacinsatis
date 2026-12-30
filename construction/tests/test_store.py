import tempfile
import unittest
from io import BytesIO
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import store
from server import import_rows

class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=store.connect(str(Path(self.temp.name)/"warehouse.db"))
        store.init_db(self.db)
        store.bootstrap(self.db,"admin","a-long-test-password")
        self.admin=self.db.execute("SELECT * FROM users").fetchone()
        self.a=self.do("project.add",name="A")["id"]
        self.b=self.do("project.add",name="B")["id"]
        self.m=self.do("material.add",project_id=self.a,code="M-1",name="Sement",unit="kisə",minimum=10)["id"]
        self.other=self.do("material.add",project_id=self.b,code="M-2",name="Kabel",unit="m",minimum=2)["id"]
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()
    def do(self,action,user=None,**body):
        return store.atomic(self.db,lambda:store.execute(self.db,user if user is not None else self.admin,{"action":action,**body}))
    def receipt(self,quantity=100,mid=None,pid=None,user=None):
        return self.do("receipt",user=user,project_id=pid if pid is not None else self.a,material_id=mid or self.m,quantity=quantity,reference="Supplier / INV-1")
    def request(self,amount=80,pid=None,mid=None,user=None):
        return self.do("request.add",user=user,project_id=pid if pid is not None else self.a,lines=[{"material_id":mid or self.m,"quantity":amount}])["id"]
    def accept(self,sid,amount,user=None,note=""):
        line=self.db.execute("SELECT * FROM shipment_lines WHERE shipment_id=?",(sid,)).fetchone()
        return self.do("shipment.receive",user=user,shipment_id=sid,lines=[{"line_id":line["id"],"quantity":amount}],note=note)
    def new_user(self,role):
        number=self.do("user.add",username=role,name=role,password="a-long-test-password",role=role)["id"]
        return store.exists(self.db,"users",number)
    def legacy_user(self,role,pid=None):
        number=self.db.execute("INSERT INTO users(username,name,password,role,project_id) VALUES(?,?,?,?,?)",
            (role,role,store.password_hash("a-long-test-password"),role,pid)).lastrowid
        return store.exists(self.db,"users",number)
    def current(self,user=None):
        return store.state(self.db,user if user is not None else self.admin)
    def request_state(self,rid):
        return next(r for r in self.current()["requests"] if r["id"]==rid)
    def shortages(self):
        return {(s["project_id"],s["material_id"]):s for s in self.current()["shortages"]}

    def test_new_install_has_no_central_warehouse(self):
        self.assertEqual([l["kind"] for l in self.current()["locations"]],["project","project"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM locations WHERE kind='central'").fetchone()[0],0)

    def test_project_required_for_catalog_receipt_import_and_purchase(self):
        for action,body in [
            ("material.add",{"code":"NEW","name":"New","unit":"kg"}),
            ("material.assign",{"material_id":self.m}),
            ("receipt",{"material_id":self.m,"quantity":2,"reference":"X"}),
            ("purchase.add",{"material_id":self.m,"quantity":2,"supplier":"X"}),
        ]:
            with self.assertRaises(store.DomainError):
                self.do(action,**body)
        with self.assertRaises(store.DomainError):
            store.atomic(self.db,lambda:store.material_import(self.db,self.admin,[{"code":"Z","name":"Z","unit":"kg"}],None))

    def test_catalog_and_balances_separate_by_project(self):
        self.receipt(20)
        result=self.do("material.add",project_id=self.b,code="M-1",name="Sement",unit="kisə")
        self.assertEqual(result["id"],self.m)
        self.assertEqual(store.balance(self.db,self.a,self.m),20000)
        self.assertEqual(store.balance(self.db,self.b,self.m),0)
        self.receipt(35,pid=self.b)
        self.assertEqual(store.balance(self.db,self.b,self.m),35000)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM materials WHERE code='M-1'").fetchone()[0],1)
        with self.assertRaises(store.DomainError):
            self.do("material.add",project_id=self.b,code="M-1",name="Sement",unit="kisə",stock=35)
        with self.assertRaises(store.DomainError):
            self.do("material.add",project_id=self.a,code="M-2",name="Kabel",unit="kg")
        self.do("material.assign",project_id=self.a,material_id=self.other,stock=0)
        self.assertTrue(self.db.execute("SELECT 1 FROM project_materials WHERE project_id=? AND material_id=?",(self.a,self.other)).fetchone())
        self.assertFalse(self.db.execute("SELECT 1 FROM stocks WHERE location_id=? AND material_id=?",(self.a,self.other)).fetchone())

    def test_manager_adds_new_material_category_and_reuses_it(self):
        manager=self.new_user("warehouse_manager")
        first=self.do("material.add",user=manager,project_id=self.a,name="Boru",unit="m",category=" Santexnika ")["id"]
        second=self.do("material.add",user=manager,project_id=self.b,name="Klapan",unit="ədəd",category="Santexnika")["id"]
        current=self.current(manager)
        self.assertEqual({m["id"]:m["category"] for m in current["materials"] if m["id"] in (first,second)}, {first:"Santexnika",second:"Santexnika"})
        self.assertEqual(store.balance(self.db,self.a,first),0)
        self.assertEqual(store.balance(self.db,self.b,second),0)

    def test_project_material_plan_and_actual_progress(self):
        manager=self.new_user("warehouse_manager")
        buyer=self.new_user("procurement")
        mid=self.do("material.add",user=manager,project_id=self.a,name="Plan kabel",unit="m",category="Elektrik",planned_quantity=5000,minimum=100)["id"]
        self.do("material.assign",user=manager,project_id=self.b,material_id=mid,planned_quantity=7000)
        def progress(pid=self.a):
            return next(x for x in self.current(manager)["project_materials"] if x["project_id"]==pid and x["material_id"]==mid)
        self.assertEqual(progress()["planned_quantity"],5000000)
        self.assertEqual(progress(self.b)["planned_quantity"],7000000)
        self.assertEqual(progress()["to_bring"],5000000)
        self.assertEqual(progress()["stock_quantity"],0)
        self.assertEqual(self.current()["requests"],[])
        self.receipt(300,mid=mid)
        with self.assertRaises(store.DomainError):
            self.do("consumption",user=manager,source_id=self.a,material_id=mid,quantity=1000)
        self.receipt(2700,mid=mid)
        self.do("consumption",user=manager,source_id=self.a,material_id=mid,quantity=1000)
        p=progress()
        self.assertEqual((p["planned_quantity"],p["received_quantity"],p["used_quantity"],p["stock_quantity"],p["to_bring"],p["remaining_use"]),
                         (5000000,3000000,1000000,2000000,2000000,4000000))
        self.assertEqual(progress(self.b)["received_quantity"],0)
        sid=self.do("transfer",user=manager,source_id=self.a,destination_id=self.b,material_id=mid,quantity=100)["shipment_id"]
        self.assertEqual(progress()["to_bring"],2100000)
        self.assertEqual(progress(self.b)["received_quantity"],0)
        self.accept(sid,50,user=manager)
        self.assertEqual(progress(self.b)["received_quantity"],50000)
        self.assertEqual(progress(self.b)["to_bring"],6950000)
        cid=self.do("contractor.add",user=manager,name="Plan contractor")["id"]
        iid=self.do("contractor.issue",user=manager,project_id=self.a,contractor_id=cid,receiver="Receiver",lines=[{"material_id":mid,"quantity":500}])["id"]
        p=progress()
        self.assertEqual((p["used_quantity"],p["contractor_quantity"],p["stock_quantity"],p["to_bring"]),(1500000,500000,1400000,2100000))
        self.assertEqual(p["remaining_use"],3500000)
        lid=self.db.execute("SELECT id FROM contractor_issue_lines WHERE issue_id=?",(iid,)).fetchone()[0]
        self.do("contractor.return",user=manager,issue_id=iid,lines=[{"line_id":lid,"quantity":200}])
        p=progress()
        self.assertEqual((p["received_quantity"],p["used_quantity"],p["contractor_quantity"],p["stock_quantity"],p["to_bring"],p["remaining_use"]),(3000000,1300000,300000,1600000,2100000,3700000))
        self.do("material.plan",user=manager,project_id=self.a,material_id=mid,planned_quantity="6000")
        self.assertEqual(progress()["to_bring"],3100000)
        self.assertEqual(progress(self.b)["planned_quantity"],7000000)
        self.assertEqual(store.exists(self.db,"materials",mid)["minimum"],100000)
        with self.assertRaises(store.DomainError):
            self.do("material.plan",user=buyer,project_id=self.a,material_id=mid,planned_quantity=9)
        with self.assertRaises(store.DomainError):
            self.do("material.plan",user=manager,project_id=self.a,material_id=mid,planned_quantity=-1)
        with self.assertRaises(store.DomainError):
            self.do("material.plan",user=manager,project_id=self.a,material_id=self.other,planned_quantity=500)
        self.do("material.plan",user=manager,project_id=self.a,material_id=mid,planned_quantity="")
        self.assertIsNone(progress()["planned_quantity"])
        self.assertIsNone(progress()["to_bring"])
        self.assertEqual(progress()["stock_quantity"],1600000)

    def test_plan_counts_contractor_delivery_and_reverses_returns(self):
        manager=self.new_user("warehouse_manager")
        self.do("material.plan",user=manager,project_id=self.a,material_id=self.m,planned_quantity=3000)
        self.receipt(200)
        def progress():
            p=next(x for x in self.current(manager)["project_materials"] if x["project_id"]==self.a and x["material_id"]==self.m)
            return tuple(p[k] for k in ("received_quantity","used_quantity","contractor_quantity","stock_quantity","to_bring","remaining_use"))
        self.assertEqual(progress(),(200000,0,0,200000,2800000,3000000))
        c=self.do("contractor.add",user=manager,name="Abadlıq")["id"]
        request=self.request(200,user=manager)
        issue=self.do("contractor.issue",user=manager,project_id=self.a,contractor_id=c,request_id=request,lines=[{"material_id":self.m,"quantity":50}])["id"]
        self.assertEqual(progress(),(200000,50000,50000,150000,2800000,2950000))
        line=self.db.execute("SELECT id FROM contractor_issue_lines WHERE issue_id=?",(issue,)).fetchone()[0]
        self.do("contractor.return",user=manager,issue_id=issue,lines=[{"line_id":line,"quantity":10}])
        self.assertEqual(progress(),(200000,40000,40000,160000,2800000,2960000))
        self.do("contractor.return",user=manager,issue_id=issue,lines=[{"line_id":line,"quantity":40}])
        self.assertEqual(progress(),(200000,0,0,200000,2800000,3000000))
        self.do("consumption",user=manager,source_id=self.a,material_id=self.m,quantity=20)
        self.assertEqual(progress(),(200000,20000,0,180000,2800000,2980000))

    def test_planned_quantity_import_and_existing_catalog_migration(self):
        self.receipt(20)
        self.db.execute("ALTER TABLE project_materials DROP COLUMN planned_quantity")
        store.init_db(self.db)
        store.init_db(self.db)
        p=next(x for x in self.current()["project_materials"] if x["project_id"]==self.a and x["material_id"]==self.m)
        self.assertIsNone(p["planned_quantity"])
        self.assertIsNone(p["remaining_use"])
        self.assertEqual(p["stock_quantity"],20000)
        self.assertEqual(p["received_quantity"],20000)
        data="Kod,Material adı,Ölçü vahidi,Planlaşdırılan miqdar,Minimum qalıq həddi\nNEW-PLAN,Boru,m,5000,200\nUNKNOWN,Armatur,kg,,0\n".encode()
        store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("plan.csv",data),self.a))
        for code,expected in [("NEW-PLAN",5000000),("UNKNOWN",None)]:
            mid=self.db.execute("SELECT id FROM materials WHERE code=?",(code,)).fetchone()[0]
            member=next(x for x in self.current()["project_materials"] if x["project_id"]==self.a and x["material_id"]==mid)
            self.assertEqual(member["planned_quantity"],expected)
            self.assertEqual(member["stock_quantity"],0)

    def test_readiness_checks_project_not_other_project(self):
        self.receipt(100,pid=self.b)
        self.receipt(30,pid=self.a)
        rid=self.request(80)
        line=self.request_state(rid)["lines"][0]
        self.assertEqual((line["quantity"],line["ready"]),(80000,30000))
        shortage=self.shortages()[(self.a,self.m)]
        self.assertEqual((shortage["stock"],shortage["to_order"]),(30000,50000))
        with self.assertRaises(store.DomainError):
            self.do("request.complete",request_id=rid)
        with self.assertRaises(store.DomainError):
            self.do("request.dispatch",request_id=rid,lines=[])
        self.receipt(50)
        self.assertEqual(self.request_state(rid)["lines"][0]["ready"],80000)
        self.do("request.complete",request_id=rid)
        self.assertEqual(self.request_state(rid)["status"],"completed")
        self.assertEqual(store.balance(self.db,self.a,self.m),80000)
        self.assertEqual(self.shortages(),{})
        self.do("consumption",source_id=self.a,material_id=self.m,quantity=10)
        self.assertEqual(store.balance(self.db,self.a,self.m),70000)

    def test_fifo_coverage_does_not_double_count_open_requests(self):
        self.receipt(100)
        r1=self.request(80);r2=self.request(80);r3=self.request(100,pid=self.b)
        self.assertEqual(self.request_state(r1)["lines"][0]["ready"],80000)
        self.assertEqual(self.request_state(r2)["lines"][0]["ready"],20000)
        self.assertEqual(self.request_state(r3)["lines"][0]["ready"],0)
        self.assertEqual(self.shortages()[(self.a,self.m)]["to_order"],60000)
        self.assertEqual(self.shortages()[(self.b,self.m)]["to_order"],100000)
        with self.assertRaises(store.DomainError):
            self.do("request.complete",request_id=r2)

    def test_transfer_partial_receipt_and_shortage_offset(self):
        self.receipt(100)
        rid=self.request(80,pid=self.b)
        manager=self.new_user("warehouse_manager")
        sid=self.do("transfer",user=manager,source_id=self.a,destination_id=self.b,material_id=self.m,quantity=60)["shipment_id"]
        self.assertEqual(store.balance(self.db,self.a,self.m),40000)
        self.assertEqual(store.balance(self.db,self.b,self.m),0)
        self.assertEqual(self.request_state(rid)["lines"][0]["ready"],0)
        self.assertEqual((self.shortages()[(self.b,self.m)]["in_transit"],self.shortages()[(self.b,self.m)]["to_order"]),(60000,20000))
        with self.assertRaises(store.DomainError):
            self.accept(sid,61,user=manager)
        self.accept(sid,20,user=manager,note="20 received")
        self.assertEqual(store.balance(self.db,self.b,self.m),20000)
        self.assertEqual(self.request_state(rid)["lines"][0]["ready"],20000)
        self.assertEqual(self.shortages()[(self.b,self.m)]["to_order"],20000)
        self.assertEqual(self.current()["shipments"][0]["status"],"partial")
        self.do("shipment.report",user=manager,shipment_id=sid,note="40 not received yet")
        self.assertTrue(self.current()["shipments"][0]["reported"])
        self.accept(sid,40,user=manager)
        self.assertEqual(store.balance(self.db,self.b,self.m),60000)
        self.assertEqual(self.current()["shipments"][0]["status"],"completed")
        with self.assertRaises(store.DomainError):
            self.accept(sid,1)
        with self.assertRaises(store.DomainError):
            self.do("transfer",source_id=self.a,destination_id=self.b,material_id=self.m,quantity=41)
        self.assertEqual(store.balance(self.db,self.a,self.m),40000)

    def test_purchase_goes_only_to_designated_project(self):
        buyer=self.new_user("procurement")
        manager=self.new_user("warehouse_manager")
        self.request(80,pid=self.a);self.request(60,pid=self.b)
        order=self.do("purchase.add",user=buyer,project_id=self.b,material_id=self.m,quantity=60,supplier="Test",unit_price="1.25",send_now=True)["id"]
        self.assertEqual(self.shortages()[(self.a,self.m)]["to_order"],80000)
        self.assertEqual(self.shortages()[(self.b,self.m)]["to_order"],0)
        self.assertEqual(store.balance(self.db,self.b,self.m),0)
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",user=buyer,purchase_id=order,quantity=20,reference="INV")
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",user=manager,purchase_id=order,project_id=self.a,quantity=20,reference="INV")
        self.do("purchase.receive",user=manager,purchase_id=order,quantity=20,reference="INV")
        self.assertEqual(store.balance(self.db,self.b,self.m),20000)
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.assertEqual(self.shortages()[(self.b,self.m)]["to_order"],0)
        self.do("purchase.receive",user=manager,purchase_id=order,quantity=40,reference="INV2")
        self.assertNotIn((self.b,self.m),self.shortages())
        self.assertEqual(self.current()["purchase_orders"][0]["project_name"],"B")

    def test_purchase_cancel_keeps_received_project_stock(self):
        order=self.do("purchase.add",project_id=self.b,material_id=self.m,quantity=50,supplier="Test",unit_price="2",send_now=True)["id"]
        self.do("purchase.receive",purchase_id=order,quantity=20,reference="INV")
        self.do("purchase.cancel",purchase_id=order)
        self.assertEqual(store.balance(self.db,self.b,self.m),20000)
        self.assertEqual(store.exists(self.db,"purchase_orders",order)["status"],"cancelled")
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",purchase_id=order,quantity=1,reference="INV")

    def test_procurement_reply_partial_dispatch_and_actual_receipt(self):
        manager=self.new_user("warehouse_manager")
        buyer=self.new_user("procurement")
        rid=self.do("request.add",user=manager,project_id=self.a,lines=[
            {"material_id":self.m,"quantity":500},{"material_id":self.other,"quantity":100}])["id"]
        original=self.request_state(rid)
        a,b=[l["id"] for l in original["lines"]]
        def reply(lines,**kw):
            return self.do("request.supply",user=buyer,request_id=rid,lines=lines,**kw)
        def progress(user=manager):
            r=next(r for r in self.current(user)["requests"] if r["id"]==rid)
            return {l["id"]:l["procurement"] for l in r["lines"]}
        selected=[{"line_id":a,"quantity":300,"unit_price":"2.50"},{"line_id":b,"quantity":40,"unit_price":"1.25"}]
        with self.assertRaises(store.DomainError) as forbidden:
            self.do("request.supply",user=manager,request_id=rid,lines=selected)
        self.assertEqual(forbidden.exception.status,403)
        with self.assertRaises(store.DomainError):
            reply([selected[0],{**selected[1],"unit_price":""}])
        self.assertEqual(self.current()["purchase_orders"],[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM purchase_batches").fetchone()[0],0)
        batch=reply(selected,expected_date="2027-01-05",note="First dispatch")
        o1,o2=batch["order_ids"]
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.assertEqual(progress()[a],{"sent":300000,"received":0,"in_transit":300000,"ordered":0,"allocated":300000,"to_order":200000})
        self.assertEqual(progress(buyer)[b]["to_order"],60000)
        order=next(o for o in self.current(manager)["purchase_orders"] if o["id"]==o1)
        self.assertEqual((order["request_id"],order["unit_price"],order["total_price"],order["batch_id"],order["expected_date"]),
                         (rid,250,75000,batch["batch_id"],"2027-01-05"))
        self.assertTrue(order["dispatched_at"])
        self.assertEqual(self.shortages()[(self.a,self.m)]["in_transit"],300000)
        # Stale/duplicate submission can't send another 300 when only 200 remains.
        with self.assertRaises(store.DomainError) as stale:
            reply([selected[0]])
        self.assertEqual(stale.exception.status,409)
        with self.assertRaises(store.DomainError) as forbidden:
            self.do("purchase.receive",user=buyer,purchase_id=o1,quantity=100,reference="X")
        self.assertEqual(forbidden.exception.status,403)
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive_batch",user=manager,batch_id=batch["batch_id"],reference="X",lines=[
                {"purchase_id":o1,"quantity":100},{"purchase_id":o2,"quantity":41}])
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.do("purchase.receive_batch",user=manager,batch_id=batch["batch_id"],lines=[
            {"purchase_id":o1,"quantity":100},{"purchase_id":o2,"quantity":40}])
        self.assertEqual(store.balance(self.db,self.a,self.m),100000)
        self.assertEqual(store.balance(self.db,self.a,self.other),40000)
        for move in self.current(manager)["movements"][:2]:
            self.assertEqual(move["actor"],manager["name"])
            self.assertEqual(move["request_id"],rid)
            self.assertTrue(move["reference"].startswith("TS-"))
            self.assertFalse(move["reference"].endswith(" / "))
        p=progress()[a]
        self.assertEqual((p["sent"],p["received"],p["in_transit"],p["to_order"]),(300000,100000,200000,200000))
        later=reply([{"line_id":a,"quantity":200,"unit_price":"2.75"}],send_now=False)
        o3=later["order_ids"][0]
        self.assertEqual(progress()[a]["ordered"],200000)
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",user=manager,purchase_id=o3,quantity=1,reference="X")
        self.do("purchase.dispatch",user=buyer,purchase_id=o3)
        self.assertEqual((progress()[a]["sent"],progress()[a]["in_transit"],progress()[a]["to_order"]),(500000,400000,0))
        self.do("purchase.receive",user=manager,purchase_id=o1,quantity=200,reference="INV-2")
        self.do("purchase.receive",user=manager,purchase_id=o3,quantity=200)
        self.assertEqual(progress()[a]["received"],500000)
        self.assertEqual(self.request_state(rid)["lines"][0]["ready"],500000)
        self.assertEqual(progress()[b]["to_order"],60000)
        self.assertEqual(len(self.current(manager)["purchase_orders"]),3)

    def test_multi_vendor_allocations_are_independent_and_total_is_validated(self):
        from server import dispatch_export, request_export
        from openpyxl import load_workbook
        manager=self.new_user("warehouse_manager")
        buyer=self.new_user("procurement")
        rid=self.request(100,user=manager)
        line=self.request_state(rid)["lines"][0]["id"]
        def reply(lines,**kw):
            return self.do("request.supply",user=buyer,request_id=rid,lines=lines,**kw)
        def allocation(q,seller,price="2.50",ref="INV"):
            return {"line_id":line,"quantity":q,"unit_price":price,"supplier":seller,"reference":ref}
        with self.assertRaises(store.DomainError) as exc:
            reply([allocation(60,"A"),allocation(50,"B")])
        self.assertEqual(exc.exception.status,409)
        self.assertEqual(self.current()["purchase_orders"],[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM purchase_batches").fetchone()[0],0)
        with self.assertRaises(store.DomainError):
            reply([allocation(30,"A"),allocation(10,"X"*161)])
        self.assertEqual(self.current()["purchase_orders"],[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM purchase_batches").fetchone()[0],0)
        items=[allocation(5,f"Satıcı {i}",str(i+1),f"INV-{i}") for i in range(10)]
        batch=reply(items,supplier="Old supplier",reference="Old invoice")
        self.assertEqual(len(batch["order_ids"]),10)
        orders={o["id"]:o for o in self.current(manager)["purchase_orders"]}
        self.assertEqual({o["batch_id"] for o in orders.values()},{batch["batch_id"]})
        for i,oid in enumerate(batch["order_ids"]):
            o=orders[oid]
            self.assertEqual((o["supplier"],o["reference"],o["quantity"],o["total_price"]),
                             (f"Satıcı {i}",f"INV-{i}",5000,(i+1)*500))
        progress=self.request_state(rid)["lines"][0]["procurement"]
        self.assertEqual((progress["sent"],progress["in_transit"],progress["to_order"]),(50000,50000,50000))
        for user in (buyer,manager):
            wb=load_workbook(BytesIO(dispatch_export(self.db,user,"batch",batch["batch_id"])),data_only=True)
            ws=wb.active
            self.assertEqual({(ws.cell(r,12).value,ws.cell(r,14).value) for r in range(5,15)},
                             {(f"Satıcı {i}",f"INV-{i}") for i in range(10)})
            self.assertEqual(ws["G15"].value,275)
            wb.close()
        # Only the two delivered vendor allocations are received.
        a,b=batch["order_ids"][:2]
        self.do("purchase.receive_batch",user=manager,batch_id=batch["batch_id"],lines=[
            {"purchase_id":a,"quantity":5},{"purchase_id":b,"quantity":2}])
        self.assertEqual(store.balance(self.db,self.a,self.m),7000)
        l=self.request_state(rid)["lines"][0]
        self.assertEqual((l["quantity"],l["procurement"]["received"],l["procurement"]["in_transit"],l["procurement"]["to_order"]),(100000,7000,43000,50000))
        # New reply can still dispatch remaining 50; legacy clients remain compatible.
        next_batch=reply([{"line_id":line,"quantity":50,"unit_price":"1"}],supplier="Legacy",reference="OLD")
        order=store.exists(self.db,"purchase_orders",next_batch["order_ids"][0])
        self.assertEqual((order["supplier"],order["reference"]),("Legacy","OLD"))
        wb=load_workbook(BytesIO(request_export(self.db,buyer,rid)),data_only=True)
        self.assertEqual(wb["Tələbnamə"]["F2"].value,100)
        self.assertEqual(wb["Tələbnamə"]["J2"].value,100)
        wb.close()

    def test_procurement_reserves_incoming_once_across_requests(self):
        self.receipt(10)
        first=self.request(80)
        second=self.request(50)
        l1=self.request_state(first)["lines"][0]["id"]
        l2=self.request_state(second)["lines"][0]["id"]
        order=self.do("request.supply",request_id=second,lines=[{"line_id":l2,"quantity":40,"unit_price":"1"}])["order_ids"][0]
        self.assertEqual(self.request_state(first)["lines"][0]["procurement"]["to_order"],70000)
        self.assertEqual(self.request_state(second)["lines"][0]["procurement"]["to_order"],10000)
        with self.assertRaises(store.DomainError):
            self.do("request.supply",request_id=first,lines=[{"line_id":l2,"quantity":1,"unit_price":"1"}])
        self.do("purchase.add",project_id=self.a,material_id=self.m,quantity=30,unit_price="1",supplier="X")
        self.assertEqual(self.request_state(first)["lines"][0]["procurement"]["to_order"],40000)
        self.assertEqual(self.request_state(second)["lines"][0]["procurement"]["to_order"],10000)
        self.do("purchase.cancel",purchase_id=order)
        self.assertEqual(self.request_state(second)["lines"][0]["procurement"]["to_order"],50000)
        self.assertEqual(self.shortages()[(self.a,self.m)]["to_order"],90000)

    def test_three_roles_permissions(self):
        manager=self.new_user("warehouse_manager")
        buyer=self.new_user("procurement")
        self.assertEqual(set(self.current()["assignable_roles"]),{"admin","warehouse_manager","procurement"})
        for old in ("director","engineer","project_manager","warehouse_worker"):
            with self.assertRaises(store.DomainError):
                self.new_user(old)
        with self.assertRaises(store.DomainError) as forbidden:
            self.do("project.add",user=manager,name="C")
        self.assertEqual(forbidden.exception.status,403)
        pid=self.do("project.add",name="C")["id"]
        mid=self.do("material.add",user=manager,project_id=pid,code="NEW",name="Armatur",unit="kg")["id"]
        with self.assertRaises(store.DomainError) as forbidden:
            self.receipt(15,mid=mid,pid=pid,user=manager)
        self.assertEqual(forbidden.exception.status,403)
        self.assertEqual(store.balance(self.db,pid,mid),0)
        self.receipt(15,mid=mid,pid=pid)
        rid=self.request(20,pid=pid,mid=mid,user=manager)
        self.assertEqual(self.shortages()[(pid,mid)]["to_order"],5000)
        self.assertEqual(self.current(manager)["users"],[])
        for kind,values in [
            ("request.add",{"project_id":pid,"lines":[{"material_id":mid,"quantity":1}]}),
            ("request.complete",{"request_id":rid}),
            ("material.add",{"project_id":pid,"code":"NO","name":"No","unit":"kg"}),
            ("project.add",{"name":"No"}),
            ("receipt",{"project_id":pid,"material_id":mid,"quantity":1,"reference":"NO"}),
            ("user.role",{"user_id":buyer["id"],"role":"admin"}),
        ]:
            with self.assertRaises(store.DomainError):
                self.do(kind,user=buyer,**values)

    def test_legacy_engineer_project_scope_and_role_reassignment(self):
        old=self.legacy_user("engineer",self.a)
        self.request(10,pid=self.b)
        rid=self.request(10,pid=self.a,user=old)
        self.assertEqual([r["id"] for r in self.current(old)["requests"]],[rid])
        self.assertEqual([p["id"] for p in self.current(old)["locations"]],[self.a])
        with self.assertRaises(store.DomainError):
            self.request(10,pid=self.b,user=old)
        self.receipt(5,pid=self.b)
        sid=self.do("transfer",source_id=self.b,destination_id=self.a,material_id=self.m,quantity=5)["shipment_id"]
        self.accept(sid,5,user=old)
        self.assertEqual(store.balance(self.db,self.a,self.m),5000)
        token=store.session_token(self.db,"engineer","a-long-test-password")
        self.do("user.role",user_id=old["id"],role="warehouse_manager")
        self.assertIsNone(store.authenticate(self.db,token))
        self.assertEqual(store.exists(self.db,"users",old["id"])["role"],"warehouse_manager")
        self.assertIsNone(store.exists(self.db,"users",old["id"])["project_id"])
        with self.assertRaises(store.DomainError):
            self.do("user.role",user_id=self.admin["id"],role="procurement")

    def test_xlsx_import_to_selected_project_and_reuse_catalog(self):
        from openpyxl import Workbook
        book=Workbook();sheet=book.active
        sheet.append(["code","name","category","unit","minimum"])
        sheet.append(["M-1","Sement","Tikinti","kisə",10])
        sheet.append(["ELE-2","Kabel","Elektrik","m",2])
        f=BytesIO();book.save(f)
        result=store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("file.xlsx",f.getvalue()),self.b))
        self.assertEqual((result["count"],result["project_id"]),(2,self.b))
        self.assertEqual(store.balance(self.db,self.b,self.m),0)
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        mid=self.db.execute("SELECT id FROM materials WHERE code='ELE-2'").fetchone()[0]
        self.assertEqual(store.balance(self.db,self.b,mid),0)
        self.assertEqual(store.balance(self.db,self.a,mid),0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM stocks").fetchone()[0],0)

    def test_csv_import_azerbaijani_and_rollback(self):
        manager=self.new_user("warehouse_manager")
        data="Kod,Material adı,Kateqoriya,Ölçü vahidi,Minimum qalıq\nMAT-4,Beton,Tikinti,m3,2\n".encode()
        store.atomic(self.db,lambda:store.material_import(self.db,manager,import_rows("list.csv",data),self.a))
        mid=self.db.execute("SELECT id FROM materials WHERE code='MAT-4'").fetchone()[0]
        self.assertEqual(store.balance(self.db,self.a,mid),0)
        self.assertIsNone(self.db.execute("SELECT * FROM movements WHERE material_id=?",(mid,)).fetchone())
        self.receipt(12.5,mid=mid)
        self.assertEqual(store.balance(self.db,self.a,mid),12500)
        bad="code,name,category,unit,minimum,stock\nMAT-5,New,Tikinti,kg,0,0\nMAT-6,Invalid,Tikinti,kg,0,10\n".encode()
        with self.assertRaises(store.DomainError):
            store.atomic(self.db,lambda:store.material_import(self.db,manager,import_rows("list.csv",bad),self.a))
        self.assertIsNone(self.db.execute("SELECT id FROM materials WHERE code='MAT-5'").fetchone())
        dup="code,name,category,unit,minimum\nMAT-7,New,Tikinti,kg,0\nM-1,Sement,Tikinti,kisə,10\n".encode()
        with self.assertRaises(store.DomainError):
            store.atomic(self.db,lambda:store.material_import(self.db,manager,import_rows("list.csv",dup),self.a))
        self.assertIsNone(self.db.execute("SELECT id FROM materials WHERE code='MAT-7'").fetchone())

    def test_legacy_five_column_xlsx(self):
        from openpyxl import Workbook
        book=Workbook();sheet=book.active
        sheet.append(["code","name","category","unit","minimum"])
        sheet.append(["ELE-1","Rozetka","Elektrik","ədəd",5])
        f=BytesIO();book.save(f)
        result=store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("file.xlsx",f.getvalue()),self.a))
        self.assertEqual(result["count"],1)

    def test_invalid_quantities_and_atomic_multi_line(self):
        for bad in [0,-1,"NaN","1.0001","Infinity","1e9999"]:
            with self.assertRaises(store.DomainError):
                self.receipt(bad)
        with self.assertRaises(store.DomainError):
            self.do("request.add",project_id=self.a,lines=[{"material_id":self.m,"quantity":1},{"material_id":self.other,"quantity":-1}])
        self.assertEqual(self.current()["requests"],[])
        self.assertFalse(self.db.execute("SELECT 1 FROM stocks WHERE material_id=? AND location_id=?",(self.other,self.a)).fetchone())

    def test_catalog_only_auto_code_and_flexible_import(self):
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM stocks").fetchone()[0],0)
        with self.assertRaises(store.DomainError):
            self.do("material.add",project_id=self.a,code="WRONG",name="Wrong",unit="kg",stock=10)
        self.assertIsNone(self.db.execute("SELECT * FROM materials WHERE code='WRONG'").fetchone())
        mid=self.do("material.add",project_id=self.a,name="Beton",unit="m3")["id"]
        code=store.exists(self.db,"materials",mid)["code"]
        self.assertTrue(code.startswith("MAT-"))
        result=store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("file.csv","Vahid,Malın adı\nm3,Beton\nkq,Armatur\n".encode()),self.b))
        self.assertEqual(result["count"],2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM project_materials WHERE material_id=?",(mid,)).fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM stocks").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM movements").fetchone()[0],0)
    def test_contractor_issue_requires_physical_stock_and_records_history(self):
        manager=self.new_user("warehouse_manager")
        buyer=self.new_user("procurement")
        cid=self.do("contractor.add",user=manager,name="Test contractor",contact="Responsible")["id"]
        def issue(q,user=manager):
            return self.do("contractor.issue",user=user,project_id=self.a,contractor_id=cid,receiver="Receiver",reference="DOC",
                lines=[{"material_id":self.m,"quantity":q}])
        with self.assertRaises(store.DomainError):
            issue(1)
        self.receipt(25)
        with self.assertRaises(store.DomainError):
            issue(26)
        with self.assertRaises(store.DomainError):
            issue(1,buyer)
        iid=issue(20)["id"]
        self.assertEqual(store.balance(self.db,self.a,self.m),5000)
        self.assertEqual(store.balance(self.db,self.b,self.m),0)
        issue_data=self.current(manager)["contractor_issues"][0]
        self.assertEqual((issue_data["id"],issue_data["contractor_name"],issue_data["project_name"],issue_data["lines"][0]["quantity"]),(iid,"Test contractor","A",20000))
        self.assertEqual(issue_data["history"][0]["contractor_name"],"Test contractor")
        self.assertEqual(issue_data["history"][0]["source_id"],self.a)
        self.assertEqual(len(self.current(buyer)["contractors"]),0)
        lid=issue_data["lines"][0]["id"]
        self.do("contractor.return",user=manager,issue_id=iid,lines=[{"line_id":lid,"quantity":3}],reference="RET")
        self.assertEqual(store.balance(self.db,self.a,self.m),8000)
        returned=self.current(manager)["contractor_issues"][0]
        self.assertEqual(returned["lines"][0]["returned"],3000)
        self.assertEqual(returned["history"][0]["kind"],"receipt")
        with self.assertRaises(store.DomainError):
            self.do("contractor.return",user=manager,issue_id=iid,lines=[{"line_id":lid,"quantity":18}])
        self.assertEqual(store.balance(self.db,self.a,self.m),8000)
    def test_contractor_multiline_issue_is_atomic(self):
        cid=self.do("contractor.add",name="C")["id"]
        self.receipt(10)
        with self.assertRaises(store.DomainError):
            self.do("contractor.issue",project_id=self.a,contractor_id=cid,lines=[{"material_id":self.m,"quantity":5},{"material_id":self.other,"quantity":1}])
        self.assertEqual(store.balance(self.db,self.a,self.m),10000)
        self.assertEqual(self.current()["contractor_issues"],[])
    def test_linked_contractor_issue_does_not_recreate_shortages(self):
        cid=self.do("contractor.add",name="C")["id"]
        self.receipt(40)
        rid=self.request(100)
        # The remaining purchase requirement is 60, not 80 after issuing 20.
        iid=self.do("contractor.issue",project_id=self.a,contractor_id=cid,request_id=rid,lines=[{"material_id":self.m,"quantity":20}])["id"]
        line=self.request_state(rid)["lines"][0]
        self.assertEqual((line["issued"],line["ready"],store.balance(self.db,self.a,self.m)),(20000,40000,20000))
        self.assertEqual(self.shortages()[(self.a,self.m)]["to_order"],60000)
        lid=self.current()["contractor_issues"][0]["lines"][0]["id"]
        self.do("contractor.return",issue_id=iid,lines=[{"line_id":lid,"quantity":5}])
        self.assertEqual(self.shortages()[(self.a,self.m)]["to_order"],60000)
        self.receipt(60)
        self.do("request.complete",request_id=rid)
        self.assertEqual(self.request_state(rid)["status"],"completed")
        with self.assertRaises(store.DomainError):
            self.do("contractor.issue",project_id=self.b,contractor_id=cid,request_id=rid,lines=[{"material_id":self.m,"quantity":1}])
    def test_session(self):
        with self.assertRaises(store.DomainError):
            store.session_token(self.db,"admin","wrong")
        token=store.session_token(self.db,"admin","a-long-test-password")
        self.assertEqual(store.authenticate(self.db,token)["role"],"admin")
        store.revoke(self.db,token)
        self.assertIsNone(store.authenticate(self.db,token))


class LegacyMigrationTests(unittest.TestCase):
    def test_migration_preserves_old_stock_requests_and_purchase_orders(self):
        with tempfile.TemporaryDirectory() as temp:
            db=store.connect(str(Path(temp)/"old.db"))
            try:
                old_schema=store.SCHEMA.replace(",\n    mode TEXT NOT NULL DEFAULT 'project' CHECK(mode IN ('project','legacy'))","")
                old_schema=old_schema.replace("    project_id INTEGER REFERENCES locations(id),\n    quantity INTEGER NOT NULL CHECK(quantity>0),","    quantity INTEGER NOT NULL CHECK(quantity>0),")
                old_schema=old_schema.replace("    received INTEGER NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=delivered),\n","").replace("    shipment_id INTEGER REFERENCES shipments(id),\n","").replace("    contractor_issue_id INTEGER REFERENCES contractor_issues(id),\n","")
                old_schema=old_schema.replace(",\n    request_line_id INTEGER REFERENCES request_lines(id),\n    batch_id INTEGER REFERENCES purchase_batches(id),\n    unit_price INTEGER CHECK(unit_price>=0), expected_date TEXT,\n    dispatched_at TEXT, dispatched_by INTEGER REFERENCES users(id)","")
                import re
                for table in ("project_materials","contractors","contractor_issues","contractor_issue_lines","purchase_batches"):
                    old_schema=re.sub(r"CREATE TABLE IF NOT EXISTS "+table+r" \(.*?\n\);\n","",old_schema,flags=re.S)
                old_schema=re.sub(r"CREATE INDEX IF NOT EXISTS contractor_[^\n]+\n","",old_schema)
                db.executescript(old_schema)
                db.executemany("INSERT INTO locations(id,name,kind,created_at) VALUES(?,?,?,?)",[(1,"Mərkəzi anbar","central",store.now()),(2,"A","project",store.now())])
                store.bootstrap(db,"admin","a-long-test-password")
                admin=db.execute("SELECT * FROM users").fetchone()
                mid=db.execute("INSERT INTO materials(code,name,unit,minimum,created_at) VALUES('OLD','Old','kg',0,?)",(store.now(),)).lastrowid
                db.executemany("INSERT INTO stocks VALUES(?,?,?)",[(1,mid,5000),(2,mid,10000)])
                def old_request(status,qty,delivered):
                    rid=db.execute("INSERT INTO requests(project_id,status,note,created_by,created_at) VALUES(2,?,'',?,?)",(status,admin["id"],store.now())).lastrowid
                    db.execute("INSERT INTO request_lines(request_id,material_id,quantity,delivered) VALUES(?,?,?,?)",(rid,mid,qty,delivered))
                    return rid
                done=old_request("completed",10000,10000)
                untouched=old_request("pending",30000,0)
                partial=old_request("partial",20000,6000)
                order=db.execute("INSERT INTO purchase_orders(material_id,quantity,status,supplier,reference,note,created_by,created_at) VALUES(?,10000,'ordered','Test','','',?,?)",(mid,admin["id"],store.now())).lastrowid
                store.init_db(db);store.init_db(db)
                self.assertEqual(store.balance(db,1,mid),5000)
                self.assertEqual(store.balance(db,2,mid),10000)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM project_materials WHERE project_id=2 AND material_id=?",(mid,)).fetchone()[0],1)
                self.assertEqual(store.exists(db,"requests",done)["mode"],"legacy")
                self.assertEqual(store.exists(db,"requests",untouched)["mode"],"project")
                self.assertEqual(store.exists(db,"requests",partial)["mode"],"legacy")
                self.assertEqual(db.execute("SELECT received FROM request_lines WHERE request_id=?",(done,)).fetchone()[0],10000)
                def do(action,**body):
                    return store.atomic(db,lambda:store.execute(db,admin,{"action":action,**body}))
                with self.assertRaises(store.DomainError):
                    do("receipt",project_id=1,material_id=mid,quantity=1,reference="no")
                new=do("request.convert",request_id=partial)["id"]
                self.assertEqual(db.execute("SELECT quantity FROM request_lines WHERE request_id=?",(new,)).fetchone()[0],14000)
                self.assertEqual(store.exists(db,"requests",partial)["status"],"rejected")
                self.assertEqual(store.exists(db,"purchase_orders",order)["project_id"],None)
                self.assertIsNone(store.exists(db,"purchase_orders",order)["unit_price"])
                do("purchase.receive",purchase_id=order,project_id=2,quantity=5,reference="INV")
                self.assertEqual(store.balance(db,2,mid),15000)
                self.assertEqual(store.balance(db,1,mid),5000)
                sid=do("transfer",source_id=1,destination_id=2,material_id=mid,quantity=5)["shipment_id"]
                lid=db.execute("SELECT id FROM shipment_lines WHERE shipment_id=?",(sid,)).fetchone()[0]
                do("shipment.receive",shipment_id=sid,lines=[{"line_id":lid,"quantity":5}])
                self.assertEqual(store.balance(db,2,mid),20000)
                self.assertNotIn(1,[l["id"] for l in store.state(db,admin)["locations"]])
            finally:
                db.close()

if __name__=="__main__":
    unittest.main()
