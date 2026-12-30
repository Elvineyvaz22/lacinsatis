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
from urllib.parse import urlsplit, parse_qs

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
        "minimum qalıq həddi":"minimum", "minimum qaliq heddi":"minimum",
        "planlaşdırılan miqdar":"planned_quantity", "planlasdirilan miqdar":"planned_quantity",
        "plan miqdarı":"planned_quantity", "plan miqdari":"planned_quantity",
        "ilkin qalıq":"stock", "ilkin qaliq":"stock", "miqdar":"stock",
    }
    keys=[aliases.get(key(x),key(x)) for x in records[0]]
    while keys and not keys[-1]:
        keys.pop()
    expected={"code","name","category","unit","minimum","planned_quantity","stock"}
    if not {"name","unit"}.issubset(keys) or len(keys)!=len(set(keys)) or not set(keys).issubset(expected):
        raise store.DomainError("Material adı və ölçü vahidi vacibdir. Kod, kateqoriya, planlaşdırılan miqdar və minimum qalıq həddi seçimlidir.")
    rows=[]
    for i,row in enumerate(records[1:],start=2):
        if not any(x is not None and str(x).strip() for x in row):
            continue
        if any(x is not None and str(x).strip() for x in row[len(keys):]):
            raise store.DomainError(f"Faylın {i}-ci sətrində artıq sütun var.")
        record={}
        for idx,k in enumerate(keys):
            v=row[idx] if idx<len(row) else None
            record[k]=(v if v not in ("",None) else 0) if k in {"minimum","stock"} else ((v if v not in ("",None) else None) if k=="planned_quantity" else (str(v).strip() if v is not None else ""))
        rows.append(record)
    return rows

def request_export(db,user,request_id):
    store.require(user,store.SUPPLY_VISIBLE)
    rid=store.ident(request_id)
    data=store.state(db,user)
    req=next((r for r in data["requests"] if r["id"]==rid),None)
    if not req or req["mode"]!="project":
        raise store.DomainError("Tələbnamə tapılmadı.",404)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb=Workbook()
    ws=wb.active
    ws.title="Tələbnamə"
    materials={m["id"]:m for m in data["materials"]}
    stocks={(s["location_id"],s["material_id"]):s["quantity"] for s in data["stocks"]}
    def add(sheet,values):
        sheet.append(values)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value,str):
                cell.data_type="s"  # Never interpret a material name or note as a formula.
    def finish(sheet,widths):
        for cell in sheet[1]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="007B72")
        for i,width in enumerate(widths,1):
            sheet.column_dimensions[get_column_letter(i)].width=width
        sheet.freeze_panes="A2"
        sheet.auto_filter.ref=sheet.dimensions
    add(ws,["Tələbnamə","Layihə","Kod","Material","Vahid","Tələb","Layihə qalığı","Təmin olunub","Sifarişdə","Cəmi göndərilib","Yolda","Qəbul edilib","Alınmalıdır","Tələbdən qalan"])
    for line in req["lines"]:
        m=materials[line["material_id"]];p=line.get("procurement",{})
        add(ws,[f"TL-{rid:05d}",req["project_name"],m["code"],m["name"],m["unit"],line["quantity"]/1000,
                stocks.get((req["project_id"],m["id"]),0)/1000,line["ready"]/1000,p.get("ordered",0)/1000,
                p.get("sent",0)/1000,p.get("in_transit",0)/1000,p.get("received",0)/1000,
                p.get("to_order",0)/1000,(line["quantity"]-line["ready"])/1000])
    finish(ws,[15,28,17,36,13,14,17,17,14,20,14,17,17,20])
    history=wb.create_sheet("Satınalmalar")
    add(history,["Sifariş","Göndəriş qrupu","Material","Vahid","Miqdar","Qəbul","Vahid qiyməti AZN","Cəmi AZN","Status","Satıcı","Göndərən","Göndərilib","Gözlənilir","Sənəd","Qeyd"])
    statuses={"ordered":"Sifariş edilib","partial":"Qismən qəbul","completed":"Tam qəbul","cancelled":"Ləğv edilib"}
    for o in data["purchase_orders"]:
        if o["request_id"]!=rid:
            continue
        add(history,[f"TS-{o['id']:05d}",f"TG-{o['batch_id']:05d}" if o["batch_id"] else "",
             o["material_name"],o["unit"],o["quantity"]/1000,o["received"]/1000,
             o["unit_price"]/100 if o["unit_price"] is not None else None,
             o["total_price"]/100 if o["total_price"] is not None else None,
             "Yoldadır" if o["status"]=="ordered" and o["dispatched_at"] else statuses[o["status"]],
             o["supplier"],o["dispatcher"] or o["creator"],o["dispatched_at"] or "",o["expected_date"] or "",o["reference"],o["note"]])
        for c in (7,8):
            history.cell(history.max_row,c).number_format="0.00"
    finish(history,[16,19,35,12,14,14,21,17,21,26,25,26,17,22,35])
    meta=wb.create_sheet("Tələbnamə məlumatı")
    add(meta,["Məlumat","Dəyər"])
    for field,value in [("Tələbnamə",f"TL-{rid:05d}"),("Layihə",req["project_name"]),("Yaradan",req["creator"]),("Tarix",req["created_at"]),("Qeyd",req["note"])]:
        add(meta,[field,value])
    finish(meta,[25,75])
    output=io.BytesIO()
    wb.save(output)
    wb.close()
    return output.getvalue()

def dispatch_orders(db,user,kind,document_id):
    """Authorize and select dispatched lines of a single procurement response or order."""
    store.require(user,store.SUPPLY_VISIBLE)
    did=store.ident(document_id)
    if kind not in {"batch","order"}:
        raise store.DomainError("Sənəd növü düzgün deyil.")
    field="batch_id" if kind=="batch" else "id"
    orders=[o for o in store.state(db,user)["purchase_orders"] if o[field]==did and o["dispatched_at"]]
    if not orders:
        raise store.DomainError("Göndəriş tapılmadı.",404)
    return did,orders

def dispatch_export(db,user,kind,document_id):
    did,orders=dispatch_orders(db,user,kind,document_id)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from datetime import datetime, timezone, timedelta
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        baku=ZoneInfo("Asia/Baku")
    except ZoneInfoNotFoundError:
        baku=timezone(timedelta(hours=4))
    def local_date(value):
        return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(baku).strftime("%Y-%m-%d %H:%M") if value else ""
    wb=Workbook()
    ws=wb.active
    ws.title="Göndəriş"
    def add(sheet,values):
        sheet.append(values)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value,str):
                cell.data_type="s"
    def finish(sheet,widths,header=1,last=None):
        for cell in sheet[header]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="007B72")
        for i,width in enumerate(widths,1):
            sheet.column_dimensions[get_column_letter(i)].width=width
        sheet.freeze_panes=f"A{header+1}"
        if last:
            sheet.auto_filter.ref=f"A{header}:{get_column_letter(len(widths))}{last}"
        sheet.sheet_properties.pageSetUpPr.fitToPage=True
        sheet.page_setup.orientation="landscape"
        sheet.page_setup.paperSize=sheet.PAPERSIZE_A4
        sheet.page_setup.fitToWidth=1
        sheet.page_setup.fitToHeight=0
        sheet.print_title_rows=f"1:{header}"
    doc_code=f"{'TG' if kind=='batch' else 'TS'}-{did:05d}"
    first=orders[0]
    add(ws,["Material göndəriş sənədi",doc_code])
    add(ws,["Layihə",first["project_name"]])
    add(ws,["Tələbnamə",f"TL-{first['request_id']:05d}" if first["request_id"] else "Tələbnaməsiz alış"])
    add(ws,["Sifariş","Kod","Material","Vahid","Göndərilib","Vahid qiyməti (AZN)","Cəmi (AZN)","Qəbul","Status","Göndərən","Göndəriş tarixi","Satıcı","Gözlənilir","Sənəd / faktura","Qeyd"])
    statuses={"ordered":"Yoldadır","partial":"Qismən qəbul edilib","completed":"Tam qəbul edilib","cancelled":"Ləğv edilib"}
    for o in orders:
        add(ws,[f"TS-{o['id']:05d}",o["code"],o["material_name"],o["unit"],o["quantity"]/1000,
                o["unit_price"]/100 if o["unit_price"] is not None else None,
                o["total_price"]/100 if o["total_price"] is not None else None,o["received"]/1000,
                statuses[o["status"]],o["dispatcher"] or o["creator"],local_date(o["dispatched_at"]),
                o["supplier"],o["expected_date"],o["reference"],o["note"]])
        for c in (6,7):
            ws.cell(ws.max_row,c).number_format="0.00"
    last=ws.max_row
    missing=sum(o["total_price"] is None for o in orders)
    add(ws,["Məlum məbləğ (AZN)" if missing else "Cəmi məbləğ (AZN)",None,None,None,None,None,sum(o["total_price"] or 0 for o in orders)/100])
    ws.cell(ws.max_row,7).number_format="0.00"
    for cell in ws[ws.max_row]:
        cell.font=Font(bold=True)
    if missing:
        add(ws,[f"{missing} sətirdə qiymət yoxdur."])
    add(ws,["Daxili göndəriş sənədi. Göndərilən miqdar faktiki qəbulu təsdiqləmir."])
    ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=15)
    ws.merge_cells("B2:O2")
    ws.merge_cells("B3:O3")
    finish(ws,[25,17,30,11,16,20,16,14,22,24,22,24,17,23,32],4,last)
    output=io.BytesIO()
    wb.save(output)
    wb.close()
    return output.getvalue()


def purchase_report_orders(db,user,order_ids,limit=50000):
    """Select exactly the authorized order rows requested for the report."""
    store.require(user,store.SUPPLY_VISIBLE)
    if not isinstance(order_ids,list) or not 1<=len(order_ids)<=limit:
        raise store.DomainError(f"Hesabat üçün 1–{limit} sifariş sətri seçin.")
    ids=[store.ident(value) for value in order_ids]
    if len(set(ids))!=len(ids):
        raise store.DomainError("Təkrarlanan sifariş sətri.")
    data=store.state(db,user)
    available={o["id"]:o for o in data["purchase_orders"]}
    if any(i not in available for i in ids):
        raise store.DomainError("Sifariş tapılmadı və ya hesabat yenilənməlidir.",404)
    return [available[i] for i in ids]

def purchase_report_export(db,user,order_ids):
    orders=purchase_report_orders(db,user,order_ids)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from datetime import datetime, timezone, timedelta
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        baku=ZoneInfo("Asia/Baku")
    except ZoneInfoNotFoundError:
        baku=timezone(timedelta(hours=4))  # Current Azerbaijani local time on slim containers.
    wb=Workbook()
    summary=wb.active
    summary.title="Material üzrə cəmi"
    details=wb.create_sheet("Satınalma tarixçəsi")
    def add(sheet,values):
        sheet.append(values)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value,str):
                cell.data_type="s"
    def finish(sheet,widths):
        for cell in sheet[1]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="007B72")
        for i,width in enumerate(widths,1):
            sheet.column_dimensions[get_column_letter(i)].width=width
        sheet.freeze_panes="A2"
        sheet.auto_filter.ref=sheet.dimensions
        sheet.sheet_properties.pageSetUpPr.fitToPage=True
        sheet.page_setup.orientation="landscape"
        sheet.page_setup.fitToWidth=1
        sheet.page_setup.fitToHeight=0
        sheet.print_title_rows="1:1"
    def local_date(value):
        if not value:
            return ""
        return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(baku).strftime("%Y-%m-%d %H:%M")
    add(summary,["Material","Kod","Vahid","Sifariş edilib","Göndərilib","Qəbul edilib","Yoldadır","Ləğv edilən qalıq","Məlum məbləğ (AZN)","Qiymətsiz sətir sayı"])
    add(details,["Sifariş","Tələbnamə","Layihə","Material","Kod","Vahid","Sifariş miqdarı","Göndərilib","Qəbul edilib","Yoldadır","Ləğv edilən qalıq","Vahid qiyməti (AZN)","Cəmi (AZN)","Status","Göndərən","Satıcı","Sifariş tarixi","Göndəriş tarixi","Sənəd","Qeyd"])
    statuses={"ordered":"Sifariş edilib","partial":"Qismən qəbul edilib","completed":"Tam qəbul edilib","cancelled":"Ləğv edilib"}
    groups={}
    for o in orders:
        cancelled=o["status"]=="cancelled"
        sent=o["quantity"] if o["dispatched_at"] else o["received"]
        transit=0 if cancelled else max(sent-o["received"],0)
        cancelled_left=o["quantity"]-o["received"] if cancelled else 0
        cost=(0 if not o["received"] else o["received_price"]) if cancelled else o["total_price"]
        g=groups.setdefault(o["material_id"],{"name":o["material_name"],"code":o["code"],"unit":o["unit"],"values":[0]*5,"cost":0,"unknown":0})
        amounts=[o["quantity"],sent,o["received"],transit,cancelled_left]
        g["values"]=[a+b for a,b in zip(g["values"],amounts)]
        if cost is None:
            g["unknown"]+=1
        else:
            g["cost"]+=cost
        add(details,[f"TS-{o['id']:05d}",f"TL-{o['request_id']:05d}" if o["request_id"] else "",o["project_name"] or "Köhnə sifariş",
             o["material_name"],o["code"],o["unit"],*(q/1000 for q in amounts),
             o["unit_price"]/100 if o["unit_price"] is not None else None,cost/100 if cost is not None else None,
             "Yoldadır" if o["status"]=="ordered" and o["dispatched_at"] else statuses[o["status"]],
             o["dispatcher"] or o["creator"],o["supplier"],local_date(o["created_at"]),local_date(o["dispatched_at"]),o["reference"],o["note"]])
        for c in (12,13):
            details.cell(details.max_row,c).number_format="0.00"
    for g in sorted(groups.values(),key=lambda x:x["name"].casefold()):
        add(summary,[g["name"],g["code"],g["unit"],*(q/1000 for q in g["values"]),g["cost"]/100,g["unknown"]])
        summary.cell(summary.max_row,9).number_format="0.00"
    finish(summary,[36,17,12,17,17,17,17,21,24,22])
    finish(details,[16,16,25,32,18,10,17,17,17,14,21,22,19,22,25,25,22,22,22,35])
    notes=wb.create_sheet("İzah")
    add(notes,["Hesabatın izahı"])
    add(notes,["Yalnız paneldə filtrdən keçən sifarişlər daxildir."])
    add(notes,["Göndərilib — göndəriş tarixçəsi; faktiki qəbul ayrıca göstərilir."])
    add(notes,["Ləğv edilibsə, yalnız qəbul olunan hissənin məbləği cəmə daxil edilir."])
    add(notes,["Qiymətsiz sətirlər ayrıca sayılır; məlum məbləğ ödəniş uçotu deyil."])
    notes.column_dimensions["A"].width=110
    output=io.BytesIO()
    wb.save(output)
    wb.close()
    return output.getvalue()

PDF_FONT_LOCK = threading.Lock()

def register_pdf_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    font_dir=Path("/usr/share/fonts/truetype/dejavu")
    with PDF_FONT_LOCK:
        for name,file in (("WarehouseSans","DejaVuSans.ttf"),("WarehouseSansBold","DejaVuSans-Bold.ttf")):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name,str(font_dir/file)))

def contractor_pdf(db,user,issue_id):
    """Return a printable handover record without altering stock or issue history."""
    store.require(user,store.OPERATORS | {"director"})
    iid=store.ident(issue_id)
    issue=db.execute("""SELECT i.*,c.name AS contractor_name,p.name AS project_name,u.name AS creator
        FROM contractor_issues i JOIN contractors c ON c.id=i.contractor_id
        JOIN locations p ON p.id=i.project_id JOIN users u ON u.id=i.created_by
        WHERE i.id=?""",(iid,)).fetchone()
    if not issue:
        raise store.DomainError("Təhvil tapılmadı.",404)
    lines=db.execute("""SELECT l.*,m.name AS material_name,m.code,m.unit
        FROM contractor_issue_lines l JOIN materials m ON m.id=l.material_id
        WHERE l.issue_id=? ORDER BY l.id""",(iid,)).fetchall()
    from datetime import datetime, timezone, timedelta
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, LongTable, TableStyle, KeepTogether
    register_pdf_fonts()
    navy=colors.HexColor("#132a3a")
    teal=colors.HexColor("#007b72")
    muted=colors.HexColor("#526475")
    line=colors.HexColor("#d6e1e9")
    fill=colors.HexColor("#f0f5f8")
    doc_id=f"PT-{iid:05d}"
    output=io.BytesIO()
    doc=SimpleDocTemplate(output,pagesize=A4,leftMargin=36,rightMargin=36,
        topMargin=39,bottomMargin=44,title=f"Podratçıya material təhvili - {doc_id}",author="Anbar")
    width=doc.width-12  # Default frame has 6 pt padding on each side.
    regular=ParagraphStyle("regular",fontName="WarehouseSans",fontSize=9,leading=13,textColor=navy,splitLongWords=True)
    bold=ParagraphStyle("bold",parent=regular,fontName="WarehouseSansBold")
    small=ParagraphStyle("small",parent=regular,fontSize=8,leading=11,textColor=muted)
    heading=ParagraphStyle("heading",parent=bold,fontSize=19,leading=25,textColor=teal)
    header=ParagraphStyle("header",parent=bold,fontSize=8,leading=11,textColor=colors.white)
    right=ParagraphStyle("right",parent=regular,alignment=2)
    def para(value,style=regular):
        value=str(value if value not in (None,"") else "—")
        safe=escape("".join(ch if ch.isprintable() or ch=="\n" else " " for ch in value))
        return Paragraph(safe.replace("\n","<br/>"),style)
    def quantity(value):
        whole,part=divmod(value,1000)
        return str(whole)+((",%03d"%part).rstrip("0") if part else "")
    date_text=datetime.fromisoformat(issue["created_at"]).astimezone(timezone(timedelta(hours=4))).strftime("%d.%m.%Y %H:%M")
    returned=[l["returned"] for l in lines]
    status=("Tam qaytarılıb" if lines and all(l["returned"]==l["quantity"] for l in lines)
        else "Qismən qaytarılıb" if any(returned) else "Təhvil verilib")
    meta=[
        ("Sənəd nömrəsi",doc_id,"Təhvil tarixi (Bakı)",date_text),
        ("Layihə",issue["project_name"],"Podratçı şirkət",issue["contractor_name"]),
        ("Təhvil verən",issue["creator"],"Təhvil alan şəxs",issue["receiver"]),
        ("Tələbnamə",f"TL-{issue['request_id']:05d}" if issue["request_id"] else None,"Təhvil sənədi",issue["reference"]),
        ("Vəziyyət",status,"Material çeşidi",len(lines)),
    ]
    meta_table=Table([[para(a,small),para(b,bold),para(c,small),para(d,bold)] for a,b,c,d in meta],
        colWidths=[width*.19,width*.31,width*.19,width*.31],hAlign="LEFT")
    meta_table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),fill),("VALIGN",(0,0),(-1,-1),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),8),("BOTTOMPADDING",(0,0),(-1,-1),8),
        ("LINEBELOW",(0,0),(-1,-1),.4,colors.white)]))
    rows=[[para(x,header) for x in ("№","Material / kod","Vahid","Təhvil verilib","Qaytarılıb","Xalis verilən")]]
    for idx,l in enumerate(lines,1):
        rows.append([para(idx),[para(l["material_name"],bold),para(l["code"],small)],para(l["unit"]),
            para(quantity(l["quantity"]),right),para(quantity(l["returned"]),right),para(quantity(l["quantity"]-l["returned"]),right)])
    material_table=LongTable(rows,colWidths=[28,width-28-62-78-72-78,62,78,72,78],repeatRows=1,hAlign="LEFT")
    material_table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),navy),("VALIGN",(0,0),(-1,-1),"TOP"),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,fill]),("TOPPADDING",(0,0),(-1,-1),8),
        ("BOTTOMPADDING",(0,0),(-1,-1),8),("LINEBELOW",(0,1),(-1,-1),.4,line)]))
    signatures=Table([[para("Təhvil verən (imza)",small),para("Təhvil alan (imza)",small)],
        [para("________________________"),para("________________________")]],colWidths=[width/2,width/2],hAlign="LEFT")
    signatures.setStyle(TableStyle([("TOPPADDING",(0,0),(-1,-1),8),("VALIGN",(0,0),(-1,-1),"TOP")]))
    story=[para("ANBAR  /  Tikinti layihələri",small),Spacer(1,6),para("Podratçıya material təhvili",heading),Spacer(1,12),
        meta_table,Spacer(1,16),para("Verilmiş materiallar",bold),Spacer(1,6),material_table,Spacer(1,12),
        para("Qeyd: "+(issue["note"] or "—")),
        Spacer(1,15),KeepTogether([signatures])]
    def footer(canvas,doc):
        canvas.setStrokeColor(line);canvas.line(42,35,A4[0]-42,35)
        canvas.setFont("WarehouseSans",8);canvas.setFillColor(muted)
        canvas.drawString(42,22,doc_id+"  /  Anbar")
        canvas.drawRightString(A4[0]-42,22,f"Səhifə {doc.page}")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()

def pdf_quantity(value):
    whole,part=divmod(value,1000)
    return str(whole)+((",%03d"%part).rstrip("0") if part else "")

def pdf_money(value):
    if value is None:
        return "—"
    whole,part=divmod(value,100)
    return f"{whole},{part:02d}"

def pdf_date(value):
    from datetime import datetime, timezone, timedelta
    if not value:
        return "—"
    return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone(timedelta(hours=4))).strftime("%d.%m.%Y %H:%M")

def pdf_order_status(o):
    return {"ordered":"Yoldadır" if o["dispatched_at"] else "Sifariş edilib","partial":"Qismən qəbul",
            "completed":"Tam qəbul","cancelled":"Ləğv edilib"}[o["status"]]

def render_purchase_pdf(title,doc_code,meta,sections):
    """Landscape A4 export with repeatable table headings and embedded Azerbaijani font."""
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4,landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle
    register_pdf_fonts()
    navy,teal,muted,line,fill=map(colors.HexColor,("#132a3a","#007b72","#526475","#d6e1e9","#f0f5f8"))
    output=io.BytesIO()
    size=landscape(A4)
    doc=SimpleDocTemplate(output,pagesize=size,leftMargin=30,rightMargin=30,topMargin=32,bottomMargin=40,title=title,author="Anbar")
    width=doc.width-12
    regular=ParagraphStyle("purchase-data",fontName="WarehouseSans",fontSize=8,leading=11,textColor=navy,splitLongWords=True)
    bold=ParagraphStyle("purchase-bold",parent=regular,fontName="WarehouseSansBold",fontSize=10,leading=14,keepWithNext=True)
    small=ParagraphStyle("purchase-small",parent=regular,textColor=muted)
    heading=ParagraphStyle("purchase-heading",parent=bold,fontSize=19,leading=25,textColor=teal)
    header=ParagraphStyle("purchase-header",parent=regular,fontName="WarehouseSansBold",textColor=colors.white)
    def para(value,style=regular):
        value=str(value if value not in (None,"") else "—")
        safe=escape("".join(ch if ch.isprintable() or ch=="\n" else " " for ch in value))
        return Paragraph(safe.replace("\n","<br/>"),style)
    story=[para("ANBAR / Tikinti layihələri",small),Spacer(1,5),para(title,heading),Spacer(1,8)]
    for label,value in meta:
        story.append(para(f"{label}: {value}",regular))
    story.append(Spacer(1,12))
    for label,headers,weights,rows in sections:
        story.append(para(label,bold))
        story.append(Spacer(1,5))
        cells=[[para(h,header) for h in headers]]+[[para(v) for v in row] for row in rows]
        table=LongTable(cells,colWidths=[width*w/sum(weights) for w in weights],repeatRows=1,splitInRow=1,hAlign="LEFT")
        table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),navy),("VALIGN",(0,0),(-1,-1),"TOP"),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,fill]),("TOPPADDING",(0,0),(-1,-1),5),
            ("BOTTOMPADDING",(0,0),(-1,-1),5),("LINEBELOW",(0,1),(-1,-1),.4,line)]))
        story.extend([table,Spacer(1,12)])
    def footer(canvas,doc):
        canvas.setStrokeColor(line);canvas.line(36,30,size[0]-36,30)
        canvas.setFont("WarehouseSans",8);canvas.setFillColor(muted)
        canvas.drawString(36,17,doc_code+" / Anbar")
        canvas.drawRightString(size[0]-36,17,f"Səhifə {doc.page}")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()

def dispatch_pdf(db,user,kind,document_id):
    did,orders=dispatch_orders(db,user,kind,document_id)
    doc_code=f"{'TG' if kind=='batch' else 'TS'}-{did:05d}"
    first=orders[0]
    total=sum(o["total_price"] or 0 for o in orders)
    missing=sum(o["total_price"] is None for o in orders)
    meta=[("Sənəd nömrəsi",doc_code),("Layihə",first["project_name"] or "Köhnə sifariş"),
          ("Tələbnamə",f"TL-{first['request_id']:05d}" if first["request_id"] else "Tələbnaməsiz alış"),
          ("Göndərən",", ".join(dict.fromkeys(o["dispatcher"] or o["creator"] for o in orders))),
          ("Göndəriş tarixi (Bakı)",", ".join(dict.fromkeys(pdf_date(o["dispatched_at"]) for o in orders))),
          ("Məlum məbləğ (AZN)" if missing else "Cəmi məbləğ (AZN)",pdf_money(total)+(f" · {missing} qiymətsiz sətir" if missing else ""))]
    rows=[]
    for o in orders:
        rows.append([f"TS-{o['id']:05d}",o["material_name"]+"\n"+o["code"],o["unit"],
            "\n".join(filter(None,[o["supplier"],o["reference"]])) or "—",pdf_quantity(o["quantity"]),
            pdf_quantity(o["received"]),pdf_money(o["unit_price"]),pdf_money(o["total_price"]),
            pdf_order_status(o),o["expected_date"] or "—",o["note"] or "—"])
    sections=[("Göndərilən materiallar",["Sifariş","Material / kod","Vahid","Satıcı / faktura","Göndərilib","Qəbul",
        "Vahid qiyməti (AZN)","Cəmi (AZN)","Status","Gözlənilir","Qeyd"],[8,18,6,13,10,7,8,9,10,9,9],rows)]
    return render_purchase_pdf("Material göndəriş sənədi",doc_code,meta,sections)

def purchase_report_pdf(db,user,order_ids):
    orders=purchase_report_orders(db,user,order_ids,limit=5000)
    groups={}
    details=[]
    total=unknown=0
    for o in orders:
        cancelled=o["status"]=="cancelled"
        sent=o["quantity"] if o["dispatched_at"] else o["received"]
        transit=0 if cancelled else max(sent-o["received"],0)
        cancelled_left=o["quantity"]-o["received"] if cancelled else 0
        cost=(0 if not o["received"] else o["received_price"]) if cancelled else o["total_price"]
        g=groups.setdefault(o["material_id"],{"name":o["material_name"],"code":o["code"],"unit":o["unit"],"values":[0]*5,"cost":0,"unknown":0})
        amounts=[o["quantity"],sent,o["received"],transit,cancelled_left]
        g["values"]=[a+b for a,b in zip(g["values"],amounts)]
        if cost is None:
            g["unknown"]+=1
            unknown+=1
        else:
            g["cost"]+=cost
            total+=cost
        details.append([f"TS-{o['id']:05d}"+(f"\nTL-{o['request_id']:05d}" if o["request_id"] else "")+"\n"+pdf_date(o["dispatched_at"] or o["created_at"]),
            o["project_name"] or "Köhnə sifariş",o["material_name"]+"\n"+o["code"]+" · "+o["unit"],
            "\n".join(filter(None,[o["dispatcher"] or o["creator"],o["supplier"],o["reference"]])) or "—",
            *(pdf_quantity(v) for v in amounts[:4]),pdf_money(o["unit_price"]),pdf_money(cost),pdf_order_status(o)])
    summary=[[g["name"]+"\n"+g["code"],g["unit"],*(pdf_quantity(v) for v in g["values"]),
        pdf_money(g["cost"]),str(g["unknown"])] for g in sorted(groups.values(),key=lambda g:g["name"].casefold())]
    meta=[("Hazırlanıb (Bakı)",pdf_date(store.now())),("Sifariş sətri",len(orders)),
          ("Layihələr",", ".join(sorted({o["project_name"] or "Köhnə sifariş" for o in orders}))),
          ("Məlum məbləğ (AZN)" if unknown else "Cəmi məbləğ (AZN)",pdf_money(total)+(f" · {unknown} qiymətsiz sətir" if unknown else ""))]
    sections=[("Material üzrə cəmi",["Material / kod","Vahid","Sifariş edilib","Göndərilib","Qəbul edilib","Yoldadır",
        "Ləğv edilən qalıq","Məbləğ (AZN)","Qiymətsiz sətir"],[25,8,10,10,10,10,12,12,9],summary),
        ("Satınalma tarixçəsi",["Sifariş / tarix","Layihə","Material / kod / vahid","Göndərən / satıcı / faktura",
        "Sifariş","Göndərilib","Qəbul","Yolda","Vahid qiyməti (AZN)","Məbləğ (AZN)","Status"],
        [12,12,18,15,7,10,7,7,9,10,10],details)]
    return render_purchase_pdf("Satınalma və göndəriş hesabatı","Satınalma hesabatı",meta,sections)

class Handler(BaseHTTPRequestHandler):
    server_version="Anbar/0.1"

    def send_payload(self, status, data, content_type="application/json; charset=utf-8",cookie=None,attachment=None):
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
        if attachment:
            self.send_header("Content-Disposition",'attachment; filename="'+attachment+'"')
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
        if path=="/api/contractor-pdf":
            db=store.connect(DB_PATH)
            try:
                user=store.authenticate(db,self.token())
                if not user:
                    raise store.DomainError("Daxil olun.",401)
                query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                if set(query)!={"issue_id"} or len(query["issue_id"])!=1:
                    raise store.DomainError("Bir təhvil sənədi seçin.")
                iid=store.ident(query["issue_id"][0])
                db.execute("BEGIN")
                content=contractor_pdf(db,user,iid)
                db.commit()
                self.send_payload(200,content,"application/pdf",attachment=f"PT-{iid:05d}.pdf")
            except store.DomainError as exc:
                self.send_payload(exc.status,{"error":str(exc)})
            except Exception:
                self.log_error("Contractor PDF export failed")
                self.send_payload(500,{"error":"PDF ixracı zamanı xəta baş verdi."})
            finally:
                db.close()
            return
        if path=="/api/dispatch-pdf":
            db=store.connect(DB_PATH)
            try:
                user=store.authenticate(db,self.token())
                if not user:
                    raise store.DomainError("Daxil olun.",401)
                query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                if set(query) not in ({"batch_id"},{"order_id"}) or any(len(v)!=1 for v in query.values()):
                    raise store.DomainError("Bir göndəriş sənədi seçin.")
                kind="batch" if "batch_id" in query else "order"
                did=store.ident(query[f"{kind}_id"][0])
                db.execute("BEGIN")
                content=dispatch_pdf(db,user,kind,did)
                db.commit()
                self.send_payload(200,content,"application/pdf",attachment=f"{'TG' if kind=='batch' else 'TS'}-{did:05d}.pdf")
            except store.DomainError as exc:
                self.send_payload(exc.status,{"error":str(exc)})
            except Exception:
                self.log_error("Dispatch PDF export failed")
                self.send_payload(500,{"error":"PDF ixracı zamanı xəta baş verdi."})
            finally:
                db.close()
            return
        if path in {"/api/request-export","/api/dispatch-export"}:
            db=store.connect(DB_PATH)
            try:
                user=store.authenticate(db,self.token())
                if not user:
                    raise store.DomainError("Daxil olun.",401)
                query=parse_qs(urlsplit(self.path).query)
                db.execute("BEGIN")
                if path=="/api/request-export":
                    rid=store.ident(query.get("request_id",[None])[0])
                    content=request_export(db,user,rid)
                    filename=f"TL-{rid:05d}.xlsx"
                else:
                    if set(query) not in ({"batch_id"},{"order_id"}) or any(len(values)!=1 for values in query.values()):
                        raise store.DomainError("Bir göndəriş sənədi seçin.")
                    kind="batch" if "batch_id" in query else "order"
                    did=store.ident(query[f"{kind}_id"][0])
                    content=dispatch_export(db,user,kind,did)
                    filename=f"{'TG' if kind=='batch' else 'TS'}-{did:05d}.xlsx"
                db.commit()
                self.send_payload(200,content,"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",attachment=filename)
            except store.DomainError as exc:
                self.send_payload(exc.status,{"error":str(exc)})
            except Exception:
                self.log_error("Request export failed")
                self.send_payload(500,{"error":"Excel ixracı zamanı xəta baş verdi."})
            finally:
                db.close()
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
            elif path=="/api/purchase-report-pdf":
                db.execute("BEGIN")
                try:
                    content=purchase_report_pdf(db,user,body.get("order_ids"))
                except store.DomainError:
                    raise
                except Exception:
                    self.log_error("Purchase report PDF export failed")
                    raise store.DomainError("PDF ixracı zamanı xəta baş verdi.",500)
                db.commit()
                self.send_payload(200,content,"application/pdf",attachment="satinalma-hesabati.pdf")
            elif path=="/api/purchase-report-export":
                db.execute("BEGIN")
                content=purchase_report_export(db,user,body.get("order_ids"))
                db.commit()
                self.send_payload(200,content,"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",attachment="satinalma-hesabati.xlsx")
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
