"""Construction inventory domain. Quantities are stored as integer thousandths."""
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

ROLES = {
    "admin": "Super Admin",
    "warehouse_manager": "Anbar müdiri",
    "procurement": "Təchizatçı",
}
# Old accounts retain their original permissions until explicitly reassigned.
LEGACY_ROLES = {
    "director": "Rəhbər (köhnə rol)",
    "engineer": "Sahə mühəndisi (köhnə rol)",
    "project_manager": "Layihə rəhbəri (köhnə rol)",
    "warehouse_worker": "Anbar işçisi (köhnə rol)",
}
OPERATORS = {"admin", "warehouse_manager"}
SCOPED = {"project_manager", "engineer"}
WAREHOUSE = {"admin", "warehouse_manager", "warehouse_worker"}
PROCUREMENT = {"admin", "procurement"}
SUPPLY_VISIBLE = WAREHOUSE | PROCUREMENT | {"director"}
CENTRAL = 1

class DomainError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def qty(value, zero=False):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or n < 0 or (not zero and n == 0) or n > 10**9 or n * 1000 != (n * 1000).to_integral_value():
            raise ValueError
        return int(n * 1000)
    except (InvalidOperation, ValueError, TypeError):
        raise DomainError("Miqdar düzgün deyil (maksimum 3 onluq rəqəm).")

def label(value, field, maxlen=160, required=True):
    if not isinstance(value, str):
        raise DomainError(field + " düzgün deyil.")
    value = value.strip()
    if (required and not value) or len(value) > maxlen:
        raise DomainError(field + " düzgün deyil.")
    return value

def ident(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise DomainError("Yanlış identifikator.")
    try:
        n = int(value)
        if n < 1:
            raise ValueError
        return n
    except ValueError:
        raise DomainError("Yanlış identifikator.")

def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
    return salt + ":" + digest

def verify_password(password, encoded):
    try:
        salt, digest = encoded.split(":")
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, AttributeError):
        return False

def connect(path):
    db = sqlite3.connect(path, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 15000")
    return db

SCHEMA = """
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL CHECK(kind IN ('central','project')), address TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL,
    project_id INTEGER REFERENCES locations(id), active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    csrf TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS materials (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL, minimum INTEGER NOT NULL CHECK(minimum>=0),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stocks (
    location_id INTEGER NOT NULL REFERENCES locations(id),
    material_id INTEGER NOT NULL REFERENCES materials(id),
    quantity INTEGER NOT NULL CHECK(quantity>=0), PRIMARY KEY(location_id,material_id)
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES locations(id),
    status TEXT NOT NULL CHECK(status IN ('pending','approved','partial','completed','rejected')),
    note TEXT NOT NULL, created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
    reviewed_by INTEGER REFERENCES users(id), reviewed_at TEXT, review_note TEXT
);
CREATE TABLE IF NOT EXISTS request_lines (
    id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id),
    material_id INTEGER NOT NULL REFERENCES materials(id), quantity INTEGER NOT NULL CHECK(quantity>0),
    delivered INTEGER NOT NULL DEFAULT 0 CHECK(delivered>=0 AND delivered<=quantity),
    received INTEGER NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=delivered),
    UNIQUE(request_id,material_id)
);
CREATE TABLE IF NOT EXISTS shipments (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('dispatch','transfer')),
    request_id INTEGER REFERENCES requests(id),
    source_id INTEGER NOT NULL REFERENCES locations(id),
    destination_id INTEGER NOT NULL REFERENCES locations(id),
    dispatched_by INTEGER NOT NULL REFERENCES users(id),
    dispatched_at TEXT NOT NULL, reference TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
    CHECK(source_id<>destination_id)
);
CREATE TABLE IF NOT EXISTS shipment_lines (
    id INTEGER PRIMARY KEY,
    shipment_id INTEGER NOT NULL REFERENCES shipments(id),
    request_line_id INTEGER REFERENCES request_lines(id),
    material_id INTEGER NOT NULL REFERENCES materials(id),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    received INTEGER NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=quantity)
);
CREATE TABLE IF NOT EXISTS shipment_events (
    id INTEGER PRIMARY KEY,
    shipment_id INTEGER NOT NULL REFERENCES shipments(id),
    kind TEXT NOT NULL CHECK(kind IN ('receipt','discrepancy')),
    actor_id INTEGER NOT NULL REFERENCES users(id),
    note TEXT NOT NULL, created_at TEXT NOT NULL, details TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS movements (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('receipt','dispatch','transfer','consumption')),
    material_id INTEGER NOT NULL REFERENCES materials(id), quantity INTEGER NOT NULL CHECK(quantity>0),
    source_id INTEGER REFERENCES locations(id), destination_id INTEGER REFERENCES locations(id),
    actor_id INTEGER NOT NULL REFERENCES users(id), request_id INTEGER REFERENCES requests(id),
    shipment_id INTEGER REFERENCES shipments(id),
    reference TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, actor_id INTEGER NOT NULL REFERENCES users(id),
    action TEXT NOT NULL, target TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    id INTEGER PRIMARY KEY, material_id INTEGER NOT NULL REFERENCES materials(id),
    quantity INTEGER NOT NULL CHECK(quantity>0),
    received INTEGER NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=quantity),
    status TEXT NOT NULL CHECK(status IN ('ordered','partial','completed','cancelled')),
    supplier TEXT NOT NULL, reference TEXT NOT NULL, note TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS movements_locations ON movements(source_id,destination_id);
CREATE INDEX IF NOT EXISTS request_lines_request ON request_lines(request_id);
CREATE INDEX IF NOT EXISTS shipment_lines_shipment ON shipment_lines(shipment_id);
CREATE INDEX IF NOT EXISTS shipment_events_shipment ON shipment_events(shipment_id);
"""
def init_db(db):
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(SCHEMA)
    db.execute("BEGIN IMMEDIATE")
    try:
        # Upgrades from the old immediate-transfer workflow: every historical
        # dispatch already credited destination stock, so consider it received.
        # Never change balances or create fictional new shipment events.
        if "received" not in {r["name"] for r in db.execute("PRAGMA table_info(request_lines)")}:
            db.execute("ALTER TABLE request_lines ADD COLUMN received INTEGER NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=delivered)")
            db.execute("UPDATE request_lines SET received=delivered")
        if "shipment_id" not in {r["name"] for r in db.execute("PRAGMA table_info(movements)")}:
            db.execute("ALTER TABLE movements ADD COLUMN shipment_id INTEGER REFERENCES shipments(id)")
        if "details" not in {r["name"] for r in db.execute("PRAGMA table_info(shipment_events)")}:
            db.execute("ALTER TABLE shipment_events ADD COLUMN details TEXT NOT NULL DEFAULT '[]'")
        db.execute("CREATE INDEX IF NOT EXISTS movements_shipment ON movements(shipment_id)")
        db.execute("INSERT OR IGNORE INTO locations(id,name,kind,created_at) VALUES(1,'Mərkəzi anbar','central',?)", (now(),))
        # 'approved' is the internal legacy label for dispatchable requests.
        db.execute("UPDATE requests SET status='approved' WHERE status='pending'")
        db.commit()
    except BaseException:
        db.rollback()
        raise

def bootstrap(db, username, password, name="Sistem administratoru"):
    if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        return False
    if not username or not password or len(password) < 12:
        raise RuntimeError("First start: set WAREHOUSE_ADMIN_USERNAME and WAREHOUSE_ADMIN_PASSWORD (at least 12 characters).")
    db.execute("INSERT INTO users(username,name,password,role) VALUES(?,?,?,'admin')", (label(username,"İstifadəçi adı"), name, password_hash(password)))
    return True

def session_token(db, username, password):
    row = db.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
    if not row or not verify_password(password,row["password"]):
        raise DomainError("İstifadəçi adı və ya şifrə yanlışdır.", 401)
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (int(time.time()),))
    db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (hashlib.sha256(token.encode()).hexdigest(),row["id"],csrf,int(time.time())+12*3600))
    return token

def authenticate(db, token):
    if not token:
        return None
    return db.execute("""SELECT u.id,u.username,u.name,u.role,u.project_id,s.csrf
       FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.active=1""",
       (hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()

def revoke(db, token):
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))

def require(user, roles):
    if user["role"] not in roles:
        raise DomainError("Bu əməliyyat üçün icazəniz yoxdur.", 403)

def project_scope(user, project):
    if user["role"] in SCOPED and user["project_id"] != project:
        raise DomainError("Bu layihəyə giriş icazəniz yoxdur.", 403)

def exists(db, table, number):
    # Only called with developer-defined table names.
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (ident(number),)).fetchone()
    if row is None:
        raise DomainError("Qeyd tapılmadı.",404)
    return row

def project(db, number):
    p = exists(db,"locations",number)
    if p["kind"] != "project":
        raise DomainError("Layihə seçilməlidir.")
    return p

def balance(db, location, material):
    row=db.execute("SELECT quantity FROM stocks WHERE location_id=? AND material_id=?",(location,material)).fetchone()
    return row[0] if row else 0

def change(db, location, material, delta):
    updated=balance(db,location,material)+delta
    if updated < 0:
        raise DomainError("Anbar qalığı kifayət etmir.",409)
    db.execute("""INSERT INTO stocks(location_id,material_id,quantity) VALUES(?,?,?)
        ON CONFLICT(location_id,material_id) DO UPDATE SET quantity=excluded.quantity""",(location,material,updated))

def movement(db, user, kind, material, amount, source, dest, reference="", note="", request_id=None,
             shipment_id=None, defer_destination=False):
    if source is not None:
        change(db,source,material,-amount)
    if dest is not None and not defer_destination:
        change(db,dest,material,amount)
    db.execute("""INSERT INTO movements(kind,material_id,quantity,source_id,destination_id,actor_id,request_id,shipment_id,reference,note,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(kind,material,amount,source,dest,user["id"],request_id,shipment_id,reference,note,now()))

def create_shipment(db,user,kind,source,dest,reference,note,request_id=None):
    return db.execute("""INSERT INTO shipments(kind,request_id,source_id,destination_id,dispatched_by,dispatched_at,reference,note)
        VALUES(?,?,?,?,?,?,?,?)""",(kind,request_id,source,dest,user["id"],now(),reference,note)).lastrowid

def ship_line(db,user,shipment,kind,source,dest,material,amount,reference,note,request_id=None,request_line_id=None):
    db.execute("""INSERT INTO shipment_lines(shipment_id,request_line_id,material_id,quantity)
        VALUES(?,?,?,?)""",(shipment,request_line_id,material,amount))
    movement(db,user,kind,material,amount,source,dest,reference,note,request_id,shipment,True)

def receiver_permission(user,shipment):
    dest=shipment["destination_id"]
    if user["role"] in OPERATORS:
        return
    if dest==CENTRAL:
        require(user,WAREHOUSE)
    else:
        require(user,SCOPED)
        project_scope(user,dest)

def update_request_status(db,request_id):
    if request_id is None:
        return
    remaining=db.execute("SELECT 1 FROM request_lines WHERE request_id=? AND received<quantity",(request_id,)).fetchone()
    dispatched=db.execute("SELECT 1 FROM request_lines WHERE request_id=? AND delivered>0",(request_id,)).fetchone()
    db.execute("UPDATE requests SET status=? WHERE id=?",
        ("completed" if not remaining else "partial" if dispatched else "approved",request_id))

def audit(db,user,action,target):
    db.execute("INSERT INTO audit(actor_id,action,target,created_at) VALUES(?,?,?,?)",(user["id"],action,str(target),now()))

def material_add(db, row):
    code=label(row.get("code"),"Material kodu",60)
    name=label(row.get("name"),"Material adı")
    unit=label(row.get("unit"),"Ölçü vahidi",24)
    category=label(row.get("category",""),"Kateqoriya",80,False)
    minimum=qty(row.get("minimum",0),True)
    if db.execute("SELECT 1 FROM materials WHERE code=?",(code,)).fetchone():
        raise DomainError(f"Material kodu artıq mövcuddur: {code}",409)
    return db.execute("INSERT INTO materials(code,name,category,unit,minimum,created_at) VALUES(?,?,?,?,?,?)",(code,name,category,unit,minimum,now())).lastrowid

def initial_stock(db,user,mid,row):
    amount=qty(row.get("stock",0),True)
    if amount:
        movement(db,user,"receipt",mid,amount,None,CENTRAL,"İlkin qalıq","Kataloq yaradılarkən ilkin qalıq")

def material_import(db,user,rows):
    require(user,{"admin","warehouse_manager"})
    if not isinstance(rows,list) or not rows or len(rows)>2000 or any(not isinstance(row,dict) for row in rows):
        raise DomainError("1–2000 material daxil edilməlidir.")
    for row in rows:
        mid=material_add(db,row)
        initial_stock(db,user,mid,row)
    audit(db,user,"materials.import",len(rows))
    return {"count":len(rows)}

def execute(db,user, body):
    if not isinstance(body,dict):
        raise DomainError("Sorğu düzgün deyil.")
    action=body.get("action")
    if action=="material.add":
        require(user,{"admin","warehouse_manager"})
        number=material_add(db,body)
        initial_stock(db,user,number,body)
        audit(db,user,action,number)
        return {"id":number}
    if action=="material.minimum":
        require(user,{"admin","warehouse_manager"})
        number=exists(db,"materials",body.get("material_id"))["id"]
        db.execute("UPDATE materials SET minimum=? WHERE id=?",(qty(body.get("minimum"),True),number))
        audit(db,user,action,number)
        return {}
    if action=="project.add":
        require(user,OPERATORS)
        number=db.execute("INSERT INTO locations(name,kind,address,created_at) VALUES(?,'project',?,?)",
             (label(body.get("name"),"Layihə adı"),label(body.get("address",""),"Ünvan",200,False),now())).lastrowid
        audit(db,user,action,number)
        return {"id":number}
    if action=="user.add":
        require(user,{"admin"})
        role=body.get("role")
        if role not in ROLES:
            raise DomainError("Rol düzgün deyil.")
        pid=None
        password=label(body.get("password"),"Şifrə",128)
        if len(password)<12:
            raise DomainError("Şifrə minimum 12 simvoldan ibarət olmalıdır.")
        number=db.execute("INSERT INTO users(username,name,password,role,project_id) VALUES(?,?,?,?,?)",
            (label(body.get("username"),"İstifadəçi adı",64),label(body.get("name"),"Ad soyad"),password_hash(password),role,pid)).lastrowid
        audit(db,user,action,number)
        return {"id":number}
    if action=="user.role":
        require(user,{"admin"})
        target=exists(db,"users",body.get("user_id"))
        role=body.get("role")
        if role not in ROLES:
            raise DomainError("Rol düzgün deyil.")
        if target["id"]==user["id"]:
            raise DomainError("Öz rolunuzu dəyişmək olmaz.",409)
        if target["role"]!=role:
            db.execute("UPDATE users SET role=?,project_id=NULL WHERE id=?",(role,target["id"]))
            db.execute("DELETE FROM sessions WHERE user_id=?",(target["id"],))
            audit(db,user,action,target["id"])
        return {}
    if action=="receipt":
        require(user,WAREHOUSE)
        material=exists(db,"materials",body.get("material_id"))["id"]
        supplier=label(body.get("reference"),"Təchizatçı / sənəd nömrəsi")
        movement(db,user,"receipt",material,qty(body.get("quantity")),None,CENTRAL,supplier,label(body.get("note",""),"Qeyd",500,False))
        return {}
    if action in {"transfer","consumption"}:
        require(user,WAREHOUSE if action=="transfer" else WAREHOUSE | {"engineer","project_manager"})
        source=project(db,body.get("source_id"))["id"]
        project_scope(user,source)
        dest=None
        if action=="transfer":
            dest=exists(db,"locations",body.get("destination_id"))["id"]
            if source==dest:
                raise DomainError("Göndərən və qəbul edən anbar eyni ola bilməz.")
        material=exists(db,"materials",body.get("material_id"))["id"]
        amount=qty(body.get("quantity"))
        reference=label(body.get("reference",""),"Sənəd",160,False)
        note=label(body.get("note",""),"Qeyd",500,False)
        if action=="transfer":
            sid=create_shipment(db,user,"transfer",source,dest,reference,note)
            ship_line(db,user,sid,"transfer",source,dest,material,amount,
                f"TT-{sid:05d}"+(" / "+reference if reference else ""),note)
            audit(db,user,"transfer.send",sid)
            return {"shipment_id":sid}
        movement(db,user,action,material,amount,source,dest,reference,note)
        return {}
    if action=="request.add":
        require(user,OPERATORS | SCOPED)
        pid=project(db,body.get("project_id"))["id"]
        project_scope(user,pid)
        lines=body.get("lines")
        if not isinstance(lines,list) or not 1<=len(lines)<=200:
            raise DomainError("1–200 material seçilməlidir.")
        number=db.execute("INSERT INTO requests(project_id,status,note,created_by,created_at) VALUES(?,'approved',?,?,?)",
            (pid,label(body.get("note",""),"Qeyd",500,False),user["id"],now())).lastrowid
        seen=set()
        for line in lines:
            if not isinstance(line,dict):
                raise DomainError("Material sətiri düzgün deyil.")
            mid=exists(db,"materials",line.get("material_id"))["id"]
            if mid in seen:
                raise DomainError("Eyni materialı iki dəfə seçməyin.")
            seen.add(mid)
            db.execute("INSERT INTO request_lines(request_id,material_id,quantity) VALUES(?,?,?)",(number,mid,qty(line.get("quantity"))))
        audit(db,user,action,number)
        return {"id":number}
    if action=="request.dispatch":
        require(user,WAREHOUSE)
        req=exists(db,"requests",body.get("request_id"))
        if req["status"] not in {"approved","partial"}:
            raise DomainError("Tələbnamə göndəriş üçün açıq deyil.",409)
        choices=body.get("lines")
        if not isinstance(choices,list) or not choices or len(choices)>200:
            raise DomainError("Göndəriləcək materialları seçin.")
        note=label(body.get("note",""),"Qeyd",500,False)
        sid=create_shipment(db,user,"dispatch",CENTRAL,req["project_id"],f"TL-{req['id']:05d}",note,req["id"])
        seen=set()
        for line in choices:
            if not isinstance(line,dict):
                raise DomainError("Material sətiri düzgün deyil.")
            lid=ident(line.get("line_id"))
            if lid in seen:
                raise DomainError("Təkrarlanan sətir.")
            seen.add(lid)
            row=db.execute("SELECT * FROM request_lines WHERE id=? AND request_id=?",(lid,req["id"])).fetchone()
            if not row:
                raise DomainError("Tələbnamə sətiri tapılmadı.",404)
            amount=qty(line.get("quantity"))
            if amount>row["quantity"]-row["delivered"]:
                raise DomainError("Tələb olunan miqdardan çox göndərilə bilməz.",409)
            ship_line(db,user,sid,"dispatch",CENTRAL,req["project_id"],row["material_id"],amount,
                f"TT-{sid:05d} / TL-{req['id']:05d}",note,req["id"],lid)
            db.execute("UPDATE request_lines SET delivered=delivered+? WHERE id=?",(amount,lid))
        update_request_status(db,req["id"])
        audit(db,user,action,req["id"])
        return {"shipment_id":sid}
    if action in {"shipment.receive","shipment.report"}:
        shipment=exists(db,"shipments",body.get("shipment_id"))
        receiver_permission(user,shipment)
        sid=shipment["id"]
        if not db.execute("SELECT 1 FROM shipment_lines WHERE shipment_id=? AND received<quantity",(sid,)).fetchone():
            raise DomainError("Göndəriş artıq tam qəbul edilib.",409)
        if action=="shipment.report":
            note=label(body.get("note"),"Miqdar fərqi / problem",500)
            db.execute("INSERT INTO shipment_events(shipment_id,kind,actor_id,note,created_at) VALUES(?,'discrepancy',?,?,?)",
                (sid,user["id"],note,now()))
            audit(db,user,action,sid)
            return {}
        choices=body.get("lines")
        if not isinstance(choices,list) or not 1<=len(choices)<=200:
            raise DomainError("Faktiki qəbul edilən materialları seçin.")
        note=label(body.get("note",""),"Qeyd",500,False)
        seen=set()
        received_details=[]
        for choice in choices:
            if not isinstance(choice,dict):
                raise DomainError("Material sətiri düzgün deyil.")
            lid=ident(choice.get("line_id"))
            if lid in seen:
                raise DomainError("Təkrarlanan sətir.")
            seen.add(lid)
            line=db.execute("SELECT * FROM shipment_lines WHERE id=? AND shipment_id=?",(lid,sid)).fetchone()
            if not line:
                raise DomainError("Göndəriş sətiri tapılmadı.",404)
            amount=qty(choice.get("quantity"))
            if amount>line["quantity"]-line["received"]:
                raise DomainError("Göndərilən qalan miqdardan çox qəbul etmək olmaz.",409)
            # Only a destination receipt credits stock. The departure already
            # reduced source stock; never deduct it for a second time.
            movement(db,user,"receipt",line["material_id"],amount,None,shipment["destination_id"],
                f"TT-{sid:05d}",note,shipment["request_id"],sid)
            db.execute("UPDATE shipment_lines SET received=received+? WHERE id=?",(amount,lid))
            if line["request_line_id"] is not None:
                db.execute("UPDATE request_lines SET received=received+? WHERE id=?",(amount,line["request_line_id"]))
            received_details.append({"material_id":line["material_id"],"quantity":amount})
        db.execute("INSERT INTO shipment_events(shipment_id,kind,actor_id,note,created_at,details) VALUES(?,'receipt',?,?,?,?)",
            (sid,user["id"],note,now(),json.dumps(received_details)))
        update_request_status(db,shipment["request_id"])
        audit(db,user,action,sid)
        return {}
    if action=="purchase.add":
        require(user,PROCUREMENT)
        mid=exists(db,"materials",body.get("material_id"))["id"]
        amount=qty(body.get("quantity"))
        number=db.execute("""INSERT INTO purchase_orders(material_id,quantity,status,supplier,reference,note,created_by,created_at)
            VALUES(?,?,'ordered',?,?,?,?,?)""",(mid,amount,label(body.get("supplier"),"Təchizatçı"),
            label(body.get("reference",""),"Sənəd nömrəsi",100,False),
            label(body.get("note",""),"Qeyd",500,False),user["id"],now())).lastrowid
        audit(db,user,action,number)
        return {"id":number}
    if action=="purchase.receive":
        require(user,WAREHOUSE)
        order=exists(db,"purchase_orders",body.get("purchase_id"))
        if order["status"] not in {"ordered","partial"}:
            raise DomainError("Bu satınalma sifarişi artıq bağlıdır.",409)
        amount=qty(body.get("quantity"))
        remaining=order["quantity"]-order["received"]
        if amount>remaining:
            raise DomainError("Sifarişin qalan miqdarından artıq mədaxil mümkün deyil.",409)
        reference=f"TS-{order['id']:05d} / {order['supplier']}"
        document=label(body.get("reference"),"Təhvil sənədi",100)
        movement(db,user,"receipt",order["material_id"],amount,None,CENTRAL,
            reference+" / "+document,label(body.get("note",""),"Qeyd",500,False))
        db.execute("UPDATE purchase_orders SET received=received+?,status=? WHERE id=?",
            (amount,"completed" if amount==remaining else "partial",order["id"]))
        audit(db,user,action,order["id"])
        return {}
    if action=="purchase.cancel":
        require(user,PROCUREMENT)
        order=exists(db,"purchase_orders",body.get("purchase_id"))
        if order["status"] not in {"ordered","partial"}:
            raise DomainError("Bu satınalma sifarişi artıq bağlıdır.",409)
        db.execute("UPDATE purchase_orders SET status='cancelled' WHERE id=?",(order["id"],))
        audit(db,user,action,order["id"])
        return {}
    raise DomainError("Naməlum əməliyyat.",404)

def atomic(db, callback):
    db.execute("BEGIN IMMEDIATE")
    try:
        result=callback()
        db.commit()
        return result
    except sqlite3.IntegrityError as exc:
        db.rollback()
        raise DomainError("Təkrarlanan və ya düzgün olmayan qeyd.",409) from exc
    except BaseException:
        db.rollback()
        raise

def state(db,user):
    def rows(sql,args=()):
        return [dict(r) for r in db.execute(sql,args)]
    scoped=user["role"] in SCOPED
    pid=user["project_id"]
    loc=rows("SELECT * FROM locations WHERE id IN (1,?) ORDER BY id",(pid,)) if scoped else rows("SELECT * FROM locations ORDER BY id")
    stock=rows("SELECT * FROM stocks WHERE location_id IN (1,?)",(pid,)) if scoped else rows("SELECT * FROM stocks")
    req=rows("SELECT r.*,u.name AS creator, p.name AS project_name, v.name AS reviewer FROM requests r JOIN users u ON u.id=r.created_by JOIN locations p ON p.id=r.project_id LEFT JOIN users v ON v.id=r.reviewed_by "+("WHERE r.project_id=? " if scoped else "")+"ORDER BY r.id DESC",(pid,) if scoped else ())
    lines=rows("SELECT l.* FROM request_lines l JOIN requests r ON r.id=l.request_id "+("WHERE r.project_id=? " if scoped else "")+"ORDER BY l.id",(pid,) if scoped else ())
    groups={}
    for line in lines:
        groups.setdefault(line["request_id"],[]).append(line)
    for r in req:
        r["lines"]=groups.get(r["id"],[])
    movement_sql="""SELECT m.*, mat.name AS material_name, mat.code, mat.unit, a.name AS actor,
        s.name AS source, d.name AS destination FROM movements m JOIN materials mat ON m.material_id=mat.id
        JOIN users a ON m.actor_id=a.id LEFT JOIN locations s ON s.id=m.source_id LEFT JOIN locations d ON d.id=m.destination_id """
    movements=rows(movement_sql+("WHERE m.source_id=? OR m.destination_id=? " if scoped else "")+"ORDER BY m.id DESC",(pid,pid) if scoped else ())
    ship_filter="WHERE (sh.source_id=? OR sh.destination_id=?) " if scoped else ""
    ship_args=(pid,pid) if scoped else ()
    shipments=rows("""SELECT sh.*,s.name AS source,d.name AS destination,u.name AS dispatcher
        FROM shipments sh JOIN locations s ON s.id=sh.source_id JOIN locations d ON d.id=sh.destination_id
        JOIN users u ON u.id=sh.dispatched_by """+ship_filter+"ORDER BY sh.id DESC",ship_args)
    ship_lines=rows("""SELECT l.*,m.name AS material_name,m.code,m.unit
        FROM shipment_lines l JOIN shipments sh ON sh.id=l.shipment_id JOIN materials m ON m.id=l.material_id """
        +ship_filter+"ORDER BY l.id",ship_args)
    ship_events=rows("""SELECT e.*,u.name AS actor FROM shipment_events e
        JOIN shipments sh ON sh.id=e.shipment_id JOIN users u ON u.id=e.actor_id """
        +ship_filter+"ORDER BY e.id DESC",ship_args)
    lines_by_ship={}
    events_by_ship={}
    for line in ship_lines:
        lines_by_ship.setdefault(line["shipment_id"],[]).append(line)
    for event in ship_events:
        event["details"]=json.loads(event["details"])
        events_by_ship.setdefault(event["shipment_id"],[]).append(event)
    for shipment in shipments:
        ship_id=shipment["id"]
        items=lines_by_ship.get(ship_id,[])
        events=events_by_ship.get(ship_id,[])
        shipment["lines"]=items
        shipment["events"]=events
        shipment["status"]="completed" if items and all(l["received"]==l["quantity"] for l in items) else "partial" if any(l["received"] for l in items) else "in_transit"
        shipment["reported"]=shipment["status"]!="completed" and any(e["kind"]=="discrepancy" for e in events)
    purchases=[]
    shortages=[]
    if user["role"] in SUPPLY_VISIBLE:
        purchases=rows("""SELECT p.*,m.name AS material_name,m.code,m.unit,u.name AS creator
          FROM purchase_orders p JOIN materials m ON m.id=p.material_id
          JOIN users u ON u.id=p.created_by ORDER BY p.id DESC""")
        # Aggregate all outstanding demand once, so the same central stock is
        # not counted separately for every project. Open purchase balances
        # offset the shortage, but are not stock until physically received.
        shortages=rows("""WITH demand AS (
          SELECT l.material_id,SUM(l.quantity-l.delivered) AS required,COUNT(DISTINCT r.id) AS request_count
          FROM request_lines l JOIN requests r ON r.id=l.request_id
          WHERE r.status IN ('approved','partial') AND l.quantity>l.delivered GROUP BY l.material_id
        ), orders AS (
          SELECT material_id,SUM(quantity-received) AS ordered FROM purchase_orders
          WHERE status IN ('ordered','partial') GROUP BY material_id
        )
        SELECT m.id AS material_id,m.name AS material_name,m.code,m.unit,
          d.required,d.request_count,COALESCE(s.quantity,0) AS stock,
          MAX(d.required-COALESCE(s.quantity,0),0) AS shortage,
          COALESCE(o.ordered,0) AS ordered,
          MAX(d.required-COALESCE(s.quantity,0)-COALESCE(o.ordered,0),0) AS to_order
        FROM demand d JOIN materials m ON m.id=d.material_id
        LEFT JOIN stocks s ON s.material_id=d.material_id AND s.location_id=1
        LEFT JOIN orders o ON o.material_id=d.material_id
        WHERE d.required>COALESCE(s.quantity,0) ORDER BY m.name""")
    public_user={key:user[key] for key in ("id","username","name","role","project_id","csrf") if key in user.keys()}
    return {"user":public_user,"roles":{**ROLES,**LEGACY_ROLES},"assignable_roles":ROLES,"locations":loc,"stocks":stock,"materials":rows("SELECT * FROM materials ORDER BY name"),
            "requests":req,"movements":movements,"shipments":shipments,
            "purchase_orders":purchases,"shortages":shortages,
            "users":rows("SELECT id,username,name,role,project_id,active FROM users ORDER BY id") if user["role"]=="admin" else []}
