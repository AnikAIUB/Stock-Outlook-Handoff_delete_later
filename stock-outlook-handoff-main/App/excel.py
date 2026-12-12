"""Small OOXML writer for the app's offline, dependency-free download."""
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import date
import re

ISO_DATE=re.compile(r"(\d{4})-(\d{2})-(\d{2})")
ISO_ANY=re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[+-]\d{2}:\d{2}|Z)?)?")
MONTHS="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

COLUMNS = (
    ("name","Item"),("sku","SKU"),("category","Category"),("unit","Stock unit"),
    ("on","On hand"),("reserved","Reserved"),("pending_issue","Pending Issue"),("free","Free"),
    ("total","Total consumption"),("use_days","Use days"),("frequency","Usage frequency"),
    ("days","Observed days"),("observed_from","Observed from"),("observed_through","Observed through"),
    ("po_count","Open PO"),("open_po_qty","Open PO Qty"),("pr_count","Open PR"),("open_pr_qty","Open PR Qty"),("short","Shortage"),("shortage_qty","Shortage Qty · Day 60"),
    ("next","Confirmed receipt"),("risk","Status"),("critical","Critical"),
)
MAIN="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG="http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT="http://schemas.openxmlformats.org/package/2006/content-types"

def col(n):
    return (col((n-1)//26) if n>26 else "")+chr(65+(n-1)%26)

def safe(value):
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(value))[:32767])

def sheet(headers, rows, percentage=-1):
    width=col(len(headers))
    parts=[f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>']
    for i,h in enumerate(headers,1):
        size=40 if h in ("Item","Category","Status","Field","Value","Stage") else max(15,len(h)+3)
        parts.append(f'<col min="{i}" max="{i}" width="{size}" customWidth="1"/>')
    parts.append('</cols><sheetData>')
    for n,row in enumerate([headers,*rows],1):
        parts.append(f'<row r="{n}">')
        for i,value in enumerate(row,1):
            if value is None: continue
            cell=f'{col(i)}{n}'
            if isinstance(value,bool):
                parts.append(f'<c r="{cell}" t="b"><v>{int(value)}</v></c>')
            elif isinstance(value,(int,float)):
                style=' s="1"' if i==percentage else ""
                parts.append(f'<c r="{cell}"{style}><v>{value}</v></c>')
            elif isinstance(value,str) and ISO_DATE.fullmatch(value):
                # Real Excel date, shown as dd-mmm-yyyy.
                serial=(date.fromisoformat(value)-date(1899,12,30)).days
                parts.append(f'<c r="{cell}" s="2"><v>{serial}</v></c>')
            else:
                value=ISO_ANY.sub(lambda m:f"{m[3]}-{MONTHS[int(m[2])-1]}-{m[1]}",str(value))
                parts.append(f'<c r="{cell}" t="inlineStr"><is><t xml:space="preserve">{safe(value)}</t></is></c>')
        parts.append('</row>')
    parts.append(f'</sheetData><autoFilter ref="A1:{width}{len(rows)+1}"/></worksheet>')
    return ''.join(parts)

def workbook(queue, pos, prs, metadata, outlook_days=60):
    headers=[(key, f"Shortage Qty · Day {outlook_days}" if key=="shortage_qty" else label) for key,label in COLUMNS]
    data=[
        ("Stock Queue",[h for _,h in headers],[[r.get(k) for k,_ in headers] for r in queue],next(i for i,(key,_) in enumerate(headers,1) if key=="frequency")),
        ("Open POs",["SKU","Item","PO","Line ID","PO approval date","Status","Open quantity","Factory eligible","Confirmed quantity","Stock unit"],pos,-1),
        ("Open PRs",["SKU","Item","Stage","Reference","Line ID","PR approval date","Status","Requested quantity","Remaining quantity","Stock unit"],prs,-1),
        ("View",["Field","Value"],metadata,-1),
    ]
    buf=BytesIO()
    with ZipFile(buf,"w",ZIP_DEFLATED) as z:
        n=len(data)
        z.writestr("[Content_Types].xml",f'<Types xmlns="{CONTENT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,n+1))+'</Types>')
        z.writestr("_rels/.rels",f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>'+''.join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i,(name,*_) in enumerate(data,1))+'</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{PKG}">'+''.join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,n+1))+f'<Relationship Id="rId{n+1}" Type="{REL}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml",f'<styleSheet xmlns="{MAIN}"><numFmts count="1"><numFmt numFmtId="164" formatCode="dd\\-mmm\\-yyyy"/></numFmts><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="10" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i,(_,headers,rows,pct) in enumerate(data,1):
            z.writestr(f"xl/worksheets/sheet{i}.xml",sheet(headers,rows,pct))
    return buf.getvalue()
