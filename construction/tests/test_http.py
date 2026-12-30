import base64
import io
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
                    return json.loads(data) if (path.startswith("/api/") or path=="/health") and not ((path.startswith(("/api/request-export?","/api/dispatch-export?","/api/contractor-pdf?","/api/dispatch-pdf?")) or path in ("/api/purchase-report-export","/api/purchase-report-pdf")) and code==200) else data
                self.assertTrue(call("/health")["ok"])
                self.assertIn(b"Anbar",call("/"))
                self.assertIn(b"requestDetail",call("/app.js"))
                call("/api/state",expect=401)
                call("/api/contractor-pdf?issue_id=1",expect=401)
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
                order=action("purchase.add",project_id=pid,material_id=mid,quantity=30,supplier="Test supplier",unit_price="1.50",send_now=True)["id"]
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
                pdf_url="/api/contractor-pdf?issue_id="+str(iid)
                before=call("/api/state")
                pdf=call(pdf_url)
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))
                with client.open(base+pdf_url,timeout=5) as res:
                    self.assertEqual(res.headers["Content-Type"],"application/pdf")
                    self.assertEqual(res.headers["Content-Disposition"],f'attachment; filename="PT-{iid:05d}.pdf"')
                self.assertEqual(call("/api/state")["stocks"],before["stocks"])
                self.assertEqual(call("/api/state")["contractor_issues"],before["contractor_issues"])
                call("/api/contractor-pdf?issue_id=999999",expect=404)
                call("/api/contractor-pdf?issue_id=1&issue_id=2",expect=400)
                # Another material must not leak into a selected-order report.
                extra=action("material.add",project_id=bpid,code="METAL",name="Metal boru",category="Metal",unit="m")["id"]
                extra_order=action("purchase.add",project_id=bpid,material_id=extra,quantity=500,unit_price="3.00",supplier="Metal seller",send_now=True)["id"]
                # A procurement response is linked to the original requisition.
                action("user.add",username="buyer",name="Buyer",password="buyer-password-long",role="procurement")
                action("user.add",username="manager",name="Manager",password="manager-password-long",role="warehouse_manager")
                new=action("request.add",project_id=bpid,lines=[{"material_id":mid,"quantity":100}])["id"]
                call("/api/logout",{},csrf)
                call("/api/login",{"username":"buyer","password":"buyer-password-long"})
                s=call("/api/state");csrf=s["user"]["csrf"]
                call(pdf_url,expect=403)
                line=next(r for r in s["requests"] if r["id"]==new)["lines"][0]
                sent=action("request.supply",request_id=new,lines=[{"line_id":line["id"],"quantity":40,"unit_price":"1.25"}])
                order=sent["order_ids"][0]
                call("/api/action",{"action":"purchase.receive","purchase_id":order,"quantity":10,"reference":"X"},csrf,expect=403)
                from openpyxl import load_workbook
                wb=load_workbook(io.BytesIO(call("/api/request-export?request_id="+str(new))),data_only=True)
                self.assertEqual(wb["Tələbnamə"]["J2"].value,40)
                self.assertEqual(wb["Tələbnamə"]["M2"].value,30)
                self.assertEqual(wb["Satınalmalar"]["G2"].value,1.25)
                self.assertEqual(wb["Satınalmalar"]["H2"].value,50)
                wb.close()
                batch_url="/api/dispatch-export?batch_id="+str(sent["batch_id"])
                shipment=load_workbook(io.BytesIO(call(batch_url)),data_only=True)
                ws=shipment["Göndəriş"]
                self.assertEqual(ws["B1"].value,f"TG-{sent['batch_id']:05d}")
                self.assertEqual(ws["B3"].value,f"TL-{new:05d}")
                self.assertEqual([ws.cell(5,c).value for c in (3,5,6,7,8,9)],["Cable",40,1.25,50,0,"Yoldadır"])
                self.assertEqual(ws["G6"].value,50)
                shipment.close()
                standalone=load_workbook(io.BytesIO(call("/api/dispatch-export?order_id="+str(extra_order))),data_only=True)
                self.assertEqual(standalone.active["B1"].value,f"TS-{extra_order:05d}")
                self.assertEqual(standalone.active["C5"].value,"Metal boru")
                standalone.close()
                pdf_batch="/api/dispatch-pdf?batch_id="+str(sent["batch_id"])
                self.assertTrue(call(pdf_batch).startswith(b"%PDF-"))
                self.assertTrue(call("/api/dispatch-pdf?order_id="+str(extra_order)).startswith(b"%PDF-"))
                call("/api/dispatch-pdf?batch_id=999999",expect=404)
                call("/api/dispatch-pdf?batch_id=1&order_id=1",expect=400)
                self.assertTrue(call("/api/purchase-report-pdf",{"order_ids":[extra_order]},csrf).startswith(b"%PDF-"))
                call("/api/purchase-report-pdf",{"order_ids":[extra_order]},expect=403)
                call("/api/purchase-report-pdf",{"order_ids":[extra_order,extra_order]},csrf,expect=400)
                call("/api/purchase-report-pdf",{"order_ids":[999999]},csrf,expect=404)
                call("/api/dispatch-export?batch_id=999999",expect=404)
                call("/api/dispatch-export?batch_id=1&order_id=1",expect=400)
                report=load_workbook(io.BytesIO(call("/api/purchase-report-export",{"order_ids":[extra_order]},csrf)),data_only=True)
                summary=report["Material üzrə cəmi"]
                details=report["Satınalma tarixçəsi"]
                self.assertEqual(summary.max_row,2)
                self.assertEqual(details.max_row,2)
                self.assertEqual(summary["A2"].value,"Metal boru")
                self.assertEqual(summary["E2"].value,500)
                self.assertEqual(summary["F2"].value,0)
                self.assertEqual(summary["G2"].value,500)
                self.assertEqual(summary["I2"].value,1500)
                self.assertEqual(details["D2"].value,"Metal boru")
                self.assertEqual(details["L2"].value,3)
                report.close()
                call("/api/purchase-report-export",{"order_ids":[extra_order]},expect=403)
                call("/api/purchase-report-export",{"order_ids":[extra_order,extra_order]},csrf,expect=400)
                call("/api/purchase-report-export",{"order_ids":[999999]},csrf,expect=404)
                call("/api/logout",{},csrf)
                call("/api/purchase-report-export",{"order_ids":[extra_order]},csrf,expect=401)
                call("/api/request-export?request_id="+str(new),expect=401)
                call(batch_url,expect=401)
                call(pdf_batch,expect=401)
                call("/api/purchase-report-pdf",{"order_ids":[extra_order]},csrf,expect=401)
                call("/api/login",{"username":"manager","password":"manager-password-long"})
                csrf=call("/api/state")["user"]["csrf"]
                self.assertTrue(call(pdf_url).startswith(b"%PDF-"))
                self.assertTrue(call(pdf_batch).startswith(b"%PDF-"))
                self.assertTrue(call("/api/purchase-report-pdf",{"order_ids":[order]},csrf).startswith(b"%PDF-"))
                call("/api/action",{"action":"receipt","project_id":bpid,"material_id":mid,"quantity":5,"reference":"UNAUTHORIZED"},csrf,expect=403)
                call("/api/action",{"action":"request.supply","request_id":new,"lines":[{"line_id":line["id"],"quantity":1,"unit_price":"1"}]},csrf,expect=403)
                action("purchase.receive_batch",batch_id=sent["batch_id"],lines=[{"purchase_id":order,"quantity":15}])
                s=call("/api/state")
                line=next(r for r in s["requests"] if r["id"]==new)["lines"][0]
                self.assertEqual((line["procurement"]["received"],line["procurement"]["in_transit"],line["procurement"]["to_order"]),(15000,25000,30000))
                report=load_workbook(io.BytesIO(call("/api/purchase-report-export",{"order_ids":[order]},csrf)),data_only=True)
                self.assertEqual(report["Material üzrə cəmi"]["A2"].value,"Cable")
                self.assertEqual(report["Material üzrə cəmi"]["E2"].value,40)
                self.assertEqual(report["Material üzrə cəmi"]["F2"].value,15)
                self.assertEqual(report["Material üzrə cəmi"]["G2"].value,25)
                report.close()
                shipment=load_workbook(io.BytesIO(call(batch_url)),data_only=True)
                self.assertEqual(shipment.active["E5"].value,40)
                self.assertEqual(shipment.active["H5"].value,15)
                shipment.close()
                call("/api/logout",{},csrf)
                call("/api/login",{"username":"buyer","password":"buyer-password-long"})
                csrf=call("/api/state")["user"]["csrf"]
                second=action("request.supply",request_id=new,lines=[{"line_id":line["id"],"quantity":10,"unit_price":"2.00"}])
                pending=action("request.supply",request_id=new,send_now=False,lines=[{"line_id":line["id"],"quantity":5,"unit_price":"2.50"}])
                call("/api/dispatch-export?batch_id="+str(pending["batch_id"]),expect=404)
                call("/api/dispatch-export?order_id="+str(pending["order_ids"][0]),expect=404)
                for batch,expected in [(sent,40),(second,10)]:
                    shipment=load_workbook(io.BytesIO(call("/api/dispatch-export?batch_id="+str(batch["batch_id"]))),data_only=True)
                    self.assertEqual(shipment.active["E5"].value,expected)
                    self.assertEqual(shipment.active["A6"].value,"Cəmi məbləğ (AZN)")
                    shipment.close()
                wb=load_workbook(io.BytesIO(call("/api/request-export?request_id="+str(new))),data_only=True)
                self.assertEqual(wb["Tələbnamə"]["F2"].value,100)
                self.assertEqual(wb["Tələbnamə"]["J2"].value,50)
                self.assertEqual(wb["Tələbnamə məlumatı"]["B2"].value,f"TL-{new:05d}")
                wb.close()
                action("purchase.dispatch",purchase_id=pending["order_ids"][0])
                shipment=load_workbook(io.BytesIO(call("/api/dispatch-export?order_id="+str(pending["order_ids"][0]))),data_only=True)
                self.assertEqual(shipment.active["E5"].value,5)
                shipment.close()
                call("/api/logout",{},csrf)
                call("/api/state",expect=401)
            finally:
                instance.shutdown()
                instance.server_close()
                thread.join()
                server.DB_PATH=old_db
if __name__=="__main__":
    unittest.main()
