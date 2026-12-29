import base64
import http.cookiejar
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
import store

class HttpTests(unittest.TestCase):
    def test_inventory_workflow(self):
        with tempfile.TemporaryDirectory() as path:
            old_db=server.DB_PATH
            server.DB_PATH=str(Path(path)/"test.db")
            db=store.connect(server.DB_PATH)
            store.init_db(db)
            store.bootstrap(db,"admin","test-password-long")
            db.close()
            instance=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
            thread=threading.Thread(target=instance.serve_forever,daemon=True)
            thread.start()
            try:
                base="http://127.0.0.1:"+str(instance.server_port)
                client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                def call(path,body=None,csrf=None,expect=200):
                    headers={"Content-Type":"application/json"}
                    if csrf: headers["X-CSRF-Token"]=csrf
                    req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
                    try:
                        with client.open(req,timeout=5) as res: code=res.status;data=res.read()
                    except urllib.error.HTTPError as e: code=e.code;data=e.read()
                    self.assertEqual(code,expect,(path,code,data))
                    return json.loads(data) if path.startswith("/api/") or path=="/health" else data
                self.assertTrue(call("/health")["ok"])
                self.assertIn(b"Anbar",call("/"))
                self.assertIn(b"requestDetail",call("/app.js"))
                call("/api/state",expect=401)
                call("/api/login",{"username":"admin","password":"test-password-long"})
                state=call("/api/state")
                csrf=state["user"]["csrf"]
                self.assertEqual(state["user"]["role"],"admin")
                self.assertNotIn("password",state["user"])
                call("/api/action",{"action":"project.add","name":"Forbidden"},expect=403)
                def action(kind,**values):return call("/api/action",{"action":kind,**values},csrf)
                pid=action("project.add",name="A",address="Baku")["id"]
                bpid=action("project.add",name="B",address="Baku")["id"]
                s=call("/api/state")
                self.assertEqual([p["kind"] for p in s["locations"]],["project","project"])
                call("/api/action",{"action":"material.add","code":"NONE","name":"No project","unit":"m"},csrf,expect=400)
                mid=action("material.add",project_id=pid,code="ELE-KAB",name="Cable",category="Electric",unit="m",minimum=10)["id"]
                data=base64.b64encode(b"code,name,category,unit,minimum\nELE-KAB,Cable,Electric,m,10\n").decode()
                call("/api/import",{"filename":"materials.csv","data":data,"project_id":bpid},csrf)
                self.assertEqual(call("/api/state")["stocks"],[])
                action("receipt",project_id=pid,material_id=mid,quantity=30,reference="TEST")
                action("receipt",project_id=bpid,material_id=mid,quantity=50,reference="TEST")
                rid=action("request.add",project_id=pid,lines=[{"material_id":mid,"quantity":80}])["id"]
                s=call("/api/state")
                self.assertEqual(s["requests"][0]["mode"],"project")
                self.assertEqual(s["requests"][0]["lines"][0]["ready"],30000)
                self.assertEqual(s["shortages"][0]["project_id"],pid)
                self.assertEqual(s["shortages"][0]["to_order"],50000)
                sid=action("transfer",source_id=bpid,destination_id=pid,material_id=mid,quantity=20)["shipment_id"]
                s=call("/api/state")
                self.assertEqual(s["shipments"][0]["status"],"in_transit")
                self.assertEqual(s["shortages"][0]["to_order"],30000)
                shipline=s["shipments"][0]["lines"][0]["id"]
                action("shipment.receive",shipment_id=sid,lines=[{"line_id":shipline,"quantity":10}])
                s=call("/api/state")
                self.assertEqual(s["shipments"][0]["status"],"partial")
                self.assertEqual(s["requests"][0]["lines"][0]["ready"],40000)
                action("shipment.report",shipment_id=sid,note="10 still missing")
                action("shipment.receive",shipment_id=sid,lines=[{"line_id":shipline,"quantity":10}])
                order=action("purchase.add",project_id=pid,material_id=mid,quantity=30,supplier="Test supplier")["id"]
                action("purchase.receive",purchase_id=order,quantity=30,reference="INV")
                s=call("/api/state")
                self.assertEqual(s["purchase_orders"][0]["status"],"completed")
                self.assertEqual(s["shortages"],[])
                self.assertEqual({x["location_id"]:x["quantity"] for x in s["stocks"] if x["material_id"]==mid},{pid:80000,bpid:30000})
                self.assertEqual(s["requests"][0]["lines"][0]["ready"],80000)
                action("request.complete",request_id=rid)
                self.assertEqual(call("/api/state")["requests"][0]["status"],"completed")
                cid=action("contractor.add",name="Test contractor")["id"]
                iid=action("contractor.issue",project_id=pid,contractor_id=cid,request_id=rid,lines=[{"material_id":mid,"quantity":20}])["id"]
                s=call("/api/state")
                self.assertEqual(next(x["quantity"] for x in s["stocks"] if x["location_id"]==pid and x["material_id"]==mid),60000)
                lid=s["contractor_issues"][0]["lines"][0]["id"]
                action("contractor.return",issue_id=iid,lines=[{"line_id":lid,"quantity":5}])
                self.assertEqual(call("/api/state")["contractor_issues"][0]["lines"][0]["returned"],5000)
                call("/api/logout",{},csrf)
                call("/api/state",expect=401)
            finally:
                instance.shutdown()
                instance.server_close()
                thread.join()
                server.DB_PATH=old_db
if __name__=="__main__":
    unittest.main()
