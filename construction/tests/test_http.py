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
                mid=action("material.add",code="ELE-KAB",name="Cable",category="Electric",unit="m",minimum=10)["id"]
                action("receipt",material_id=mid,quantity=50,reference="TEST")
                rid=action("request.add",project_id=pid,lines=[{"material_id":mid,"quantity":80}])["id"]
                s=call("/api/state")
                self.assertEqual(s["requests"][0]["status"],"approved")
                self.assertEqual(s["shortages"][0]["to_order"],30000)
                line=s["requests"][0]["lines"][0]
                self.assertEqual(line["delivered"],0)
                sid=action("request.dispatch",request_id=rid,lines=[{"line_id":line["id"],"quantity":50}])["shipment_id"]
                s=call("/api/state")
                self.assertEqual(s["requests"][0]["status"],"partial")
                self.assertEqual({x["location_id"]:x["quantity"] for x in s["stocks"]},{1:0})
                self.assertEqual(s["shipments"][0]["status"],"in_transit")
                shipline=s["shipments"][0]["lines"][0]["id"]
                action("shipment.receive",shipment_id=sid,lines=[{"line_id":shipline,"quantity":30}])
                s=call("/api/state")
                self.assertEqual(s["shipments"][0]["status"],"partial")
                self.assertEqual({x["location_id"]:x["quantity"] for x in s["stocks"]},{1:0,pid:30000})
                action("shipment.report",shipment_id=sid,note="20 still missing")
                action("shipment.receive",shipment_id=sid,lines=[{"line_id":shipline,"quantity":20}])
                s=call("/api/state")
                self.assertEqual({x["location_id"]:x["quantity"] for x in s["stocks"]},{1:0,pid:50000})
                order=action("purchase.add",material_id=mid,quantity=30,supplier="Test supplier")["id"]
                action("purchase.receive",purchase_id=order,quantity=30,reference="INV")
                s=call("/api/state")
                self.assertEqual(s["purchase_orders"][0]["status"],"completed")
                self.assertEqual(s["shortages"],[])
                call("/api/logout",{},csrf)
                call("/api/state",expect=401)
            finally:
                instance.shutdown()
                instance.server_close()
                thread.join()
                server.DB_PATH=old_db
if __name__=="__main__":
    unittest.main()
