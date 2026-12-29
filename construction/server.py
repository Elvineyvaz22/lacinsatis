"""Standalone construction inventory application (Python 3.12)."""
import base64
import binascii
import csv
import io
import json
import os
import sqlite3
import threading
import time
import zipfile
from collections import defaultdict, deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import store

ROOT = Path(__file__).resolve().parent
DB_PATH = os.getenv("WAREHOUSE_DB",str(ROOT/"data"/"warehouse.db"))
SECURE = os.getenv("WAREHOUSE_SECURE_COOKIE","0") == "1"
HOST = os.getenv("WAREHOUSE_HOST","127.0.0.1")
PORT = int(os.getenv("WAREHOUSE_PORT","8080"))
STATIC = {"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
ATTEMPTS = defaultdict(deque)
LOCK = threading.Lock()

def import_rows(filename,data):
    if len(data)>5*1024*1024:
        raise store.DomainError("Fayl maksimum 5 MB ola bilər.")
    if filename.lower().endswith(".csv"):
        try:
            sample=data.decode("utf-8-sig")
            dialect=csv.Sniffer().sniff(sample[:4096],delimiters=",;\t")
            records=list(csv.reader(io.StringIO(sample),dialect))
        except (UnicodeDecodeError,csv.Error):
            raise store.DomainError("UTF-8 CSV faylı oxunmadı.")
    elif filename.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if sum(entry.file_size for entry in archive.infolist())>30*1024*1024:
                    raise ValueError("oversize archive")
            workbook=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
            try:
                records=list(workbook.active.iter_rows(max_row=2002,max_col=12,values_only=True))
            finally:
                workbook.close()
        except Exception as exc:
            raise store.DomainError("Excel faylı oxunmadı.") from exc
    else:
        raise store.DomainError("Yalnız .xlsx və .csv faylı qəbul edilir.")
    if not records:
        raise store.DomainError("Fayl boşdur.")
    def key(value):
        return str(value or "").strip().casefold().replace("\u0307","")
    aliases={
        "kod":"code", "sku":"code", "material kodu":"code", "material adı":"name", "material adi":"name",
        "material":"name", "malın adı":"name", "malin adi":"name", "məhsul adı":"name", "mehsul adi":"name",
        "ad":"name", "kateqoriya":"category", "ölçü vahidi":"unit", "olcu vahidi":"unit", "vahid":"unit",
        "minimum qalıq":"minimum", "minimum qaliq":"minimum", "minimum hədd":"minimum",
        "ilkin qalıq":"stock", "ilkin qaliq":"stock", "miqdar":"stock",
    }
    keys=[aliases.get(key(x),key(x)) for x in records[0]]
    while keys and not keys[-1]:
        keys.pop()
    expected={"code","name","category","unit","minimum","stock"}
    if not {"name","unit"}.issubset(keys) or len(keys)!=len(set(keys)) or not set(keys).issubset(expected):
        raise store.DomainError("Material adı və ölçü vahidi vacibdir. Kod, kateqoriya və minimum hədd seçimlidir.")
    rows=[]
    for i,row in enumerate(records[1:],start=2):
        if not any(x is not None and str(x).strip() for x in row):
            continue
        if any(x is not None and str(x).strip() for x in row[len(keys):]):
            raise store.DomainError(f"Faylın {i}-ci sətrində artıq sütun var.")
        record={}
        for idx,k in enumerate(keys):
            v=row[idx] if idx<len(row) else None
            record[k]=(v if v not in ("",None) else 0) if k in {"minimum","stock"} else (str(v).strip() if v is not None else "")
        rows.append(record)
    return rows

class Handler(BaseHTTPRequestHandler):
    server_version="Anbar/0.1"

    def send_payload(self, status, data, content_type="application/json; charset=utf-8",cookie=None):
        if content_type.startswith("application/json"):
            data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if SECURE:
            self.send_header("Strict-Transport-Security","max-age=31536000")
        if cookie:
            self.send_header("Set-Cookie",cookie)
        self.end_headers()
        self.wfile.write(data)

    def token(self):
        try:
            cookie=SimpleCookie(self.headers.get("Cookie",""))
            return cookie["warehouse_session"].value
        except (KeyError,ValueError):
            return None

    def cookie(self,token="",age=0):
        return "warehouse_session="+token+"; Path=/; HttpOnly; SameSite=Strict; Max-Age="+str(age)+("; Secure" if SECURE else "")

    def read_json(self,limit=8*1024*1024):
        if self.headers.get_content_type()!="application/json":
            raise store.DomainError("JSON sorğusu tələb edilir.",415)
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=limit:
                raise store.DomainError("Sorğunun ölçüsü düzgün deyil.",413)
            body=json.loads(self.rfile.read(length))
            if not isinstance(body,dict):
                raise ValueError
            return body
        except (ValueError,UnicodeError) as exc:
            raise store.DomainError("Sorğu düzgün deyil.") from exc

    def do_GET(self):
        path=urlsplit(self.path).path
        if path in STATIC:
            filename,content_type=STATIC[path]
            self.send_payload(200,(ROOT/"static"/filename).read_bytes(),content_type)
            return
        if path=="/health":
            self.send_payload(200,{"ok":True})
            return
        if path=="/api/state":
            db=store.connect(DB_PATH)
            try:
                user=store.authenticate(db,self.token())
                if not user:
                    raise store.DomainError("Daxil olun.",401)
                db.execute("BEGIN")
                result=store.state(db,user)
                db.commit()
                self.send_payload(200,result)
            except store.DomainError as exc:
                self.send_payload(exc.status,{"error":str(exc)})
            except Exception:
                self.log_error("GET state failed")
                self.send_payload(500,{"error":"Server xətası."})
            finally:
                db.close()
            return
        self.send_payload(404,{"error":"Səhifə tapılmadı."})

    def do_POST(self):
        path=urlsplit(self.path).path
        db=store.connect(DB_PATH)
        try:
            # Explicitly reject cross-origin writes; auth writes also require the JSON CSRF header.
            if self.headers.get("Sec-Fetch-Site")=="cross-site":
                raise store.DomainError("Sorğu rədd edildi.",403)
            origin=self.headers.get("Origin")
            if origin and urlsplit(origin).netloc!=self.headers.get("Host"):
                raise store.DomainError("Sorğu rədd edildi.",403)
            body=self.read_json()
            if path=="/api/login":
                ip=self.client_address[0]
                timestamp=time.monotonic()
                with LOCK:
                    recent=ATTEMPTS[ip]
                    while recent and timestamp-recent[0]>300:
                        recent.popleft()
                    if len(recent)>=20:
                        raise store.DomainError("Çox cəhd edildi. 5 dəqiqə gözləyin.",429)
                    recent.append(timestamp)
                username=store.label(body.get("username"),"İstifadəçi adı",64)
                password=body.get("password")
                if not isinstance(password,str) or len(password)>128:
                    raise store.DomainError("İstifadəçi adı və ya şifrə yanlışdır.",401)
                token=store.session_token(db,username,password)
                self.send_payload(200,{"ok":True},cookie=self.cookie(token,12*3600))
                return
            user=store.authenticate(db,self.token())
            if not user:
                raise store.DomainError("Daxil olun.",401)
            import hmac
            if not hmac.compare_digest(self.headers.get("X-CSRF-Token",""),user["csrf"]):
                raise store.DomainError("Sessiya etibarsızdır. Səhifəni yeniləyin.",403)
            if path=="/api/logout":
                store.revoke(db,self.token())
                self.send_payload(200,{"ok":True},cookie=self.cookie())
            elif path=="/api/action":
                result=store.atomic(db,lambda:store.execute(db,user,body))
                self.send_payload(200,result)
            elif path=="/api/import":
                store.require(user,{"admin","warehouse_manager"})
                try:
                    data=base64.b64decode(body.get("data",""),validate=True)
                except (ValueError,TypeError,binascii.Error):
                    raise store.DomainError("Fayl düzgün deyil.")
                rows=import_rows(store.label(body.get("filename"),"Fayl adı",200),data)
                result=store.atomic(db,lambda:store.material_import(db,user,rows,body.get("project_id")))
                self.send_payload(200,result)
            else:
                raise store.DomainError("Səhifə tapılmadı.",404)
        except store.DomainError as exc:
            self.send_payload(exc.status,{"error":str(exc)})
        except (sqlite3.Error,TypeError,KeyError,ValueError):
            self.log_error("POST failed")
            self.send_payload(500,{"error":"Server xətası."})
        finally:
            db.close()

def main():
    Path(DB_PATH).parent.mkdir(parents=True,exist_ok=True)
    db=store.connect(DB_PATH)
    try:
        store.init_db(db)
        store.bootstrap(db,os.getenv("WAREHOUSE_ADMIN_USERNAME"),os.getenv("WAREHOUSE_ADMIN_PASSWORD"))
    finally:
        db.close()
    print(f"Anbar paneli: http://{HOST}:{PORT}",flush=True)
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()

if __name__=="__main__":
    main()
