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
    def new_user(self,role,pid=None):
        number=self.do("user.add",username=role,name=role,password="a-long-test-password",role=role,project_id=pid)["id"]
        return self.db.execute("SELECT * FROM users WHERE id=?",(number,)).fetchone()
    def test_stock_lifecycle(self):
        self.receipt()
        rid=self.request(120)
        self.assertEqual(store.balance(self.db,1,self.m),100000)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"approved")
        self.assertIsNone(store.exists(self.db,"requests",rid)["reviewed_by"])
        self.send(rid,100)
        self.assertEqual(store.balance(self.db,1,self.m),0)
        self.assertEqual(store.balance(self.db,self.a,self.m),100000)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"partial")
        self.receipt(30)
        self.send(rid,20)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"completed")
        self.assertEqual(store.balance(self.db,1,self.m),10000)
        self.assertEqual(store.balance(self.db,self.a,self.m),120000)
        with self.assertRaises(store.DomainError):
            self.send(rid,1)
        self.do("transfer",source_id=self.a,destination_id=self.b,material_id=self.m,quantity=50)
        self.do("consumption",source_id=self.b,material_id=self.m,quantity=12.5)
        self.do("transfer",source_id=self.b,destination_id=1,material_id=self.m,quantity=7.5)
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
    def test_permissions_and_scope(self):
        engineer=self.new_user("engineer",self.a)
        manager=self.new_user("warehouse_manager")
        director=self.new_user("director")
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
        self.do("request.dispatch",user=manager,request_id=rid,lines=[{"line_id":self.line(rid)["id"],"quantity":1}])
        self.assertEqual(store.balance(self.db,self.a,self.m),1000)
        self.assertNotIn("password",store.state(self.db,engineer)["user"])
    def test_direct_requests_and_legacy_migration(self):
        rid=self.request()
        self.db.execute("UPDATE requests SET status='pending' WHERE id=?",(rid,))
        store.init_db(self.db)
        self.assertEqual(store.exists(self.db,"requests",rid)["status"],"approved")
        self.assertEqual(set(store.state(self.db,self.admin)["assignable_roles"]),{"admin","engineer","warehouse_manager","procurement","director"})
    def test_procurement_shortage_and_receipt(self):
        procurement=self.new_user("procurement")
        warehouse=self.new_user("warehouse_manager")
        engineer=self.new_user("engineer",self.a)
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
    def test_session(self):
        with self.assertRaises(store.DomainError):
            store.session_token(self.db,"admin","wrong")
        token=store.session_token(self.db,"admin","a-long-test-password")
        self.assertEqual(store.authenticate(self.db,token)["role"],"admin")
        store.revoke(self.db,token)
        self.assertIsNone(store.authenticate(self.db,token))
if __name__=="__main__":
    unittest.main()
