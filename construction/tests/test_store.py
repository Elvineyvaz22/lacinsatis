import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import store
from server import import_rows

class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=store.connect(str(Path(self.temp.name)/"warehouse.db"))
        store.init_db(self.db)
        store.bootstrap(self.db,"admin","a-long-test-password")
        self.admin=self.db.execute("SELECT * FROM users").fetchone()
        self.a=self.do("project.add",name="A")["id"]
        self.b=self.do("project.add",name="B")["id"]
        self.m=self.do("material.add",code="M-1",name="Sement",unit="kisə",minimum=10)["id"]
        self.other=self.do("material.add",code="M-2",name="Kabel",unit="m",minimum=2)["id"]
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()
    def do(self,action,user=None,**body):
        return store.atomic(self.db,lambda:store.execute(self.db,user or self.admin,{"action":action,**body}))
    def receipt(self,quantity=100,mid=None):
        return self.do("receipt",material_id=mid or self.m,quantity=quantity,reference="Supplier / INV-1")
    def request(self,amount=80,pid=None):
        return self.do("request.add",project_id=pid or self.a,lines=[{"material_id":self.m,"quantity":amount}])["id"]
    def line(self,rid):
        return self.db.execute("SELECT * FROM request_lines WHERE request_id=?",(rid,)).fetchone()
    def send(self,rid,amount):
        return self.do("request.dispatch",request_id=rid,lines=[{"line_id":self.line(rid)["id"],"quantity":amount}])
    def accept(self,sid,amount,user=None,note=""):
        line=self.db.execute("SELECT * FROM shipment_lines WHERE shipment_id=?",(sid,)).fetchone()
        return self.do("shipment.receive",user=user,shipment_id=sid,lines=[{"line_id":line["id"],"quantity":amount}],note=note)
    def new_user(self,role,pid=None):
        number=self.do("user.add",username=role,name=role,password="a-long-test-password",role=role,project_id=pid)["id"]
        return self.db.execute("SELECT * FROM users WHERE id=?",(number,)).fetchone()
    def legacy_user(self,role,pid=None,username=None):
        number=self.db.execute("INSERT INTO users(username,name,password,role,project_id) VALUES(?,?,?,?,?)",
            (username or role,role,store.password_hash("a-long-test-password"),role,pid)).lastrowid
        return store.exists(self.db,"users",number)
    def test_stock_lifecycle(self):
        self.receipt()
        rid=self.request(120)
        self.assertEqual(store.balance(self.db,1,self.m),100000)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"approved")
        self.assertIsNone(store.exists(self.db,"requests",rid)["reviewed_by"])
        sid=self.send(rid,100)["shipment_id"]
        self.assertEqual(store.balance(self.db,1,self.m),0)
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.accept(sid,70,note="70 received")
        self.assertEqual(store.balance(self.db,self.a,self.m),70000)
        self.assertEqual(store.state(self.db,self.admin)["shipments"][0]["status"],"partial")
        self.do("shipment.report",shipment_id=sid,note="30 still missing")
        self.assertTrue(store.state(self.db,self.admin)["shipments"][0]["reported"])
        self.accept(sid,30)
        self.assertEqual(store.balance(self.db,self.a,self.m),100000)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"partial")
        self.receipt(30)
        second=self.send(rid,20)["shipment_id"]
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"partial")
        self.assertEqual(store.balance(self.db,1,self.m),10000)
        self.assertEqual(store.balance(self.db,self.a,self.m),100000)
        self.accept(second,20)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"completed")
        self.assertEqual(store.balance(self.db,self.a,self.m),120000)
        with self.assertRaises(store.DomainError):
            self.send(rid,1)
        transfer=self.do("transfer",source_id=self.a,destination_id=self.b,material_id=self.m,quantity=50)["shipment_id"]
        self.assertEqual(store.balance(self.db,self.b,self.m),0)
        self.accept(transfer,50)
        self.do("consumption",source_id=self.b,material_id=self.m,quantity=12.5)
        returned=self.do("transfer",source_id=self.b,destination_id=1,material_id=self.m,quantity=7.5)["shipment_id"]
        self.accept(returned,7.5)
        self.assertEqual(store.balance(self.db,self.a,self.m),70000)
        self.assertEqual(store.balance(self.db,self.b,self.m),30000)
        self.assertEqual(store.balance(self.db,1,self.m),17500)
    def test_atomic_failed_multiline(self):
        self.receipt(100)
        self.receipt(1,self.other)
        rid=self.do("request.add",project_id=self.a,lines=[{"material_id":self.m,"quantity":10},{"material_id":self.other,"quantity":10}])["id"]
        lines=self.db.execute("SELECT * FROM request_lines WHERE request_id=? ORDER BY id",(rid,)).fetchall()
        with self.assertRaises(store.DomainError):
            self.do("request.dispatch",request_id=rid,lines=[{"line_id":l["id"],"quantity":10} for l in lines])
        self.assertEqual(store.balance(self.db,1,self.m),100000)
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.assertEqual(self.line(rid)["delivered"],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM shipments").fetchone()[0],0)
    def test_permissions_and_scope(self):
        engineer=self.legacy_user("engineer",self.a)
        manager=self.new_user("warehouse_manager")
        director=self.legacy_user("director")
        with self.assertRaises(store.DomainError):
            self.new_user("project_manager",self.b)
        with self.assertRaises(store.DomainError):
            self.do("receipt",user=engineer,material_id=self.m,quantity=1,reference="x")
        with self.assertRaises(store.DomainError):
            self.do("request.add",user=engineer,project_id=self.b,lines=[{"material_id":self.m,"quantity":1}])
        rid=self.do("request.add",user=engineer,project_id=self.a,lines=[{"material_id":self.m,"quantity":1}])["id"]
        with self.assertRaises(store.DomainError):
            self.do("request.approve",user=manager,request_id=rid)
        with self.assertRaises(store.DomainError):
            self.do("material.add",user=director,code="NEW",name="New",unit="kg")
        other=self.request(pid=self.b)
        self.assertEqual([r["id"] for r in store.state(self.db,engineer)["requests"]],[rid])
        self.assertEqual([r["id"] for r in store.state(self.db,manager)["requests"]],[other,rid])
        self.receipt(1)
        sid=self.do("request.dispatch",user=manager,request_id=rid,lines=[{"line_id":self.line(rid)["id"],"quantity":1}])["shipment_id"]
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.accept(sid,1,user=manager)
        self.assertEqual(store.balance(self.db,self.a,self.m),1000)
        self.assertNotIn("password",store.state(self.db,engineer)["user"])
    def test_shipment_receipt_permissions_and_quantities(self):
        outsider=self.legacy_user("engineer",self.b,username="other")
        engineer=self.legacy_user("engineer",self.a)
        manager=self.new_user("warehouse_manager")
        purchaser=self.new_user("procurement")
        self.receipt(100)
        rid=self.request(100)
        sid=self.send(rid,100)["shipment_id"]
        self.assertEqual(store.balance(self.db,self.a,self.m),0)
        self.assertEqual(store.state(self.db,outsider)["shipments"],[])
        for invalid in (outsider,purchaser):
            with self.assertRaises(store.DomainError):
                self.accept(sid,20,user=invalid)
        with self.assertRaises(store.DomainError):
            self.accept(sid,101,user=engineer)
        self.accept(sid,20,user=engineer,note="20 received")
        self.assertEqual(store.balance(self.db,self.a,self.m),20000)
        self.assertEqual(self.line(rid)["received"],20000)
        state=store.state(self.db,engineer)
        self.assertEqual(state["shipments"][0]["events"][0]["actor"],engineer["name"])
        self.assertEqual(state["shipments"][0]["events"][0]["details"][0]["quantity"],20000)
        self.assertEqual(state["shipments"][0]["status"],"partial")
        self.assertEqual(store.balance(self.db,1,self.m),0)
        self.accept(sid,80,user=engineer)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"completed")
        with self.assertRaises(store.DomainError):
            self.accept(sid,1,user=engineer)
        # Transfer to another project may only be accepted by the destination.
        tid=self.do("transfer",user=manager,source_id=self.a,destination_id=self.b,material_id=self.m,quantity=10)["shipment_id"]
        with self.assertRaises(store.DomainError):
            self.accept(tid,10,user=engineer)
        self.accept(tid,10,user=outsider)
        self.assertEqual(store.balance(self.db,self.b,self.m),10000)
        self.assertEqual(store.balance(self.db,self.a,self.m),90000)
    def test_legacy_dispatch_migration_preserves_balances(self):
        # Simulate a pre-upgrade database whose dispatch had already credited stock.
        with tempfile.TemporaryDirectory() as temp:
            db=store.connect(str(Path(temp)/"old.db"))
            try:
                old_schema=store.SCHEMA.replace("    received INTEGER NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=delivered),\n","").replace("    shipment_id INTEGER REFERENCES shipments(id),\n","")
                db.executescript(old_schema)
                db.execute("INSERT INTO locations(id,name,kind,created_at) VALUES(1,'Mərkəzi anbar','central',?)",(store.now(),))
                store.bootstrap(db,"admin","a-long-test-password")
                admin=db.execute("SELECT * FROM users").fetchone()
                pid=store.atomic(db,lambda:store.execute(db,admin,{"action":"project.add","name":"Legacy"}))["id"]
                mid=store.atomic(db,lambda:store.execute(db,admin,{"action":"material.add","code":"OLD","name":"Legacy","unit":"kg"}))["id"]
                rid=db.execute("INSERT INTO requests(project_id,status,note,created_by,created_at) VALUES(?,'completed','',?,?)",(pid,admin["id"],store.now())).lastrowid
                db.execute("INSERT INTO request_lines(request_id,material_id,quantity,delivered) VALUES(?,?,10000,10000)",(rid,mid))
                db.execute("INSERT INTO stocks VALUES(?,?,10000)",(pid,mid))
                store.init_db(db)
                store.init_db(db)
                line=db.execute("SELECT * FROM request_lines WHERE request_id=?",(rid,)).fetchone()
                self.assertEqual(line["received"],10000)
                self.assertEqual(store.balance(db,pid,mid),10000)
                self.assertEqual(store.state(db,admin)["shipments"],[])
            finally:
                db.close()
    def test_direct_requests_and_legacy_migration(self):
        rid=self.request()
        self.db.execute("UPDATE requests SET status='pending' WHERE id=?",(rid,))
        store.init_db(self.db)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"approved")
        self.assertEqual(set(store.state(self.db,self.admin)["assignable_roles"]),{"admin","warehouse_manager","procurement"})
    def test_three_roles_and_manager_workflow(self):
        manager=self.new_user("warehouse_manager")
        buyer=self.new_user("procurement")
        # All new operational tasks can be performed by the same warehouse manager.
        for old in ("engineer","director","project_manager","warehouse_worker"):
            with self.assertRaises(store.DomainError):
                self.new_user(old,self.a)
        pid=self.do("project.add",user=manager,name="New project")["id"]
        mid=self.do("material.add",user=manager,code="NEW1",name="Armatur",unit="kg",stock=15)["id"]
        self.assertEqual(store.balance(self.db,1,mid),15000)
        rid=self.do("request.add",user=manager,project_id=pid,lines=[{"material_id":mid,"quantity":20}])["id"]
        self.assertEqual(store.state(self.db,buyer)["shortages"][0]["to_order"],5000)
        sid=self.do("request.dispatch",user=manager,request_id=rid,lines=[{"line_id":self.line(rid)["id"],"quantity":15}])["shipment_id"]
        with self.assertRaises(store.DomainError):
            self.accept(sid,15,user=buyer)
        self.accept(sid,15,user=manager)
        self.assertEqual(store.balance(self.db,pid,mid),15000)
        self.do("consumption",user=manager,source_id=pid,material_id=mid,quantity=5)
        self.assertEqual(store.balance(self.db,pid,mid),10000)
        self.assertEqual(store.state(self.db,manager)["users"],[])
        for kind,values in [
            ("request.add",{"project_id":pid,"lines":[{"material_id":mid,"quantity":1}]}),
            ("material.add",{"code":"NO","name":"No","unit":"kg"}),
            ("project.add",{"name":"No"}),
            ("receipt",{"material_id":mid,"quantity":1,"reference":"NO"}),
        ]:
            with self.assertRaises(store.DomainError):
                self.do(kind,user=buyer,**values)
    def test_reassign_legacy_account_and_revoke_session(self):
        legacy=self.legacy_user("engineer",self.a)
        token=store.session_token(self.db,legacy["username"],"a-long-test-password")
        manager=self.new_user("warehouse_manager")
        with self.assertRaises(store.DomainError):
            self.do("user.role",user=manager,user_id=legacy["id"],role="admin")
        with self.assertRaises(store.DomainError):
            self.do("user.role",user_id=self.admin["id"],role="procurement")
        self.do("user.role",user_id=legacy["id"],role="warehouse_manager")
        self.assertIsNone(store.authenticate(self.db,token))
        updated=store.exists(self.db,"users",legacy["id"])
        self.assertEqual(updated["role"],"warehouse_manager")
        self.assertIsNone(updated["project_id"])
        token=store.session_token(self.db,legacy["username"],"a-long-test-password")
        self.assertEqual(store.authenticate(self.db,token)["role"],"warehouse_manager")
    def test_procurement_shortage_and_receipt(self):
        procurement=self.new_user("procurement")
        warehouse=self.new_user("warehouse_manager")
        engineer=self.legacy_user("engineer",self.a)
        self.receipt(100)
        self.request(80,self.a)
        self.request(80,self.b)
        summary=store.state(self.db,procurement)["shortages"][0]
        self.assertEqual((summary["required"],summary["stock"],summary["shortage"],summary["to_order"]),(160000,100000,60000,60000))
        self.assertEqual(store.state(self.db,engineer)["shortages"],[])
        self.assertEqual(store.state(self.db,engineer)["purchase_orders"],[])
        order=self.do("purchase.add",user=procurement,material_id=self.m,quantity=60,supplier="Test supplier")["id"]
        summary=store.state(self.db,procurement)["shortages"][0]
        self.assertEqual((summary["ordered"],summary["to_order"]),(60000,0))
        self.assertEqual(store.balance(self.db,1,self.m),100000)
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",user=procurement,purchase_id=order,quantity=10,reference="INV")
        self.do("purchase.receive",user=warehouse,purchase_id=order,quantity=20,reference="INV")
        self.assertEqual(store.balance(self.db,1,self.m),120000)
        self.assertEqual(store.exists(self.db,"purchase_orders",order)["status"],"partial")
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",user=warehouse,purchase_id=order,quantity=45,reference="INV2")
        self.do("purchase.receive",user=warehouse,purchase_id=order,quantity=40,reference="INV2")
        self.assertEqual(store.balance(self.db,1,self.m),160000)
        self.assertEqual(store.exists(self.db,"purchase_orders",order)["status"],"completed")
        self.assertEqual(store.state(self.db,procurement)["shortages"],[])
    def test_purchase_cancel_keeps_received_stock(self):
        order=self.do("purchase.add",material_id=self.m,quantity=50,supplier="Test")["id"]
        self.do("purchase.receive",purchase_id=order,quantity=20,reference="INV")
        self.do("purchase.cancel",purchase_id=order)
        self.assertEqual(store.balance(self.db,1,self.m),20000)
        self.assertEqual(store.exists(self.db,"purchase_orders",order)["status"],"cancelled")
        with self.assertRaises(store.DomainError):
            self.do("purchase.receive",purchase_id=order,quantity=1,reference="INV")
    def test_invalid_and_duplicate(self):
        for bad in [0,-1,"NaN","1.0001","Infinity","1e9999"]:
            with self.assertRaises(store.DomainError):
                self.receipt(bad)
        with self.assertRaises(store.DomainError):
            self.do("material.add",code="m-1",name="Duplicate",unit="kg")
        self.assertEqual(store.balance(self.db,1,self.m),0)
    def test_import_rollback(self):
        data="code,name,category,unit,minimum\nM-3,Armatur,Tikinti,kg,5\nM-1,Duplicate,Tikinti,kg,0\n".encode()
        with self.assertRaises(store.DomainError):
            store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("file.csv",data)))
        self.assertIsNone(self.db.execute("SELECT * FROM materials WHERE code='M-3'").fetchone())
    def test_xlsx_import(self):
        from io import BytesIO
        from openpyxl import Workbook
        book=Workbook();sheet=book.active
        sheet.append(["code","name","category","unit","minimum"])
        sheet.append(["ELE-1","Rozetka","Elektrik","ədəd",5])
        f=BytesIO();book.save(f)
        result=store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("file.xlsx",f.getvalue())))
        self.assertEqual(result["count"],1)
        self.assertEqual(self.db.execute("SELECT minimum FROM materials WHERE code='ELE-1'").fetchone()[0],5000)
    def test_import_with_initial_stock_and_azerbaijani_columns(self):
        manager=self.new_user("warehouse_manager")
        data="Kod,Material adı,Kateqoriya,Ölçü vahidi,Minimum qalıq,İlkin qalıq\nMAT-4,Beton,Tikinti,m3,2,12.5\n".encode()
        result=store.atomic(self.db,lambda:store.material_import(self.db,manager,import_rows("list.csv",data)))
        self.assertEqual(result["count"],1)
        mid=self.db.execute("SELECT id FROM materials WHERE code='MAT-4'").fetchone()[0]
        self.assertEqual(store.balance(self.db,1,mid),12500)
        movement=self.db.execute("SELECT * FROM movements WHERE material_id=?",(mid,)).fetchone()
        self.assertEqual((movement["kind"],movement["actor_id"],movement["quantity"]),("receipt",manager["id"],12500))
        # Negative opening stock or a repeated code rolls the entire file back.
        bad="code,name,category,unit,minimum,stock\nMAT-5,New,Tikinti,kg,0,10\nMAT-6,Invalid,Tikinti,kg,0,-1\n".encode()
        with self.assertRaises(store.DomainError):
            store.atomic(self.db,lambda:store.material_import(self.db,manager,import_rows("list.csv",bad)))
        self.assertIsNone(self.db.execute("SELECT id FROM materials WHERE code='MAT-5'").fetchone())
    def test_xlsx_initial_stock(self):
        from io import BytesIO
        from openpyxl import Workbook
        book=Workbook();sheet=book.active
        sheet.append(["code","name","category","unit","minimum","stock"])
        sheet.append(["ELE-2","Kabel","Elektrik","m",2,100])
        f=BytesIO();book.save(f)
        store.atomic(self.db,lambda:store.material_import(self.db,self.admin,import_rows("file.xlsx",f.getvalue())))
        mid=self.db.execute("SELECT id FROM materials WHERE code='ELE-2'").fetchone()[0]
        self.assertEqual(store.balance(self.db,1,mid),100000)
    def test_session(self):
        with self.assertRaises(store.DomainError):
            store.session_token(self.db,"admin","wrong")
        token=store.session_token(self.db,"admin","a-long-test-password")
        self.assertEqual(store.authenticate(self.db,token)["role"],"admin")
        store.revoke(self.db,token)
        self.assertIsNone(store.authenticate(self.db,token))
if __name__=="__main__":
    unittest.main()
