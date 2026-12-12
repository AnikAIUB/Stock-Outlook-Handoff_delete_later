import argparse
import errno
import http.client
import json
import math
import os
import secrets
import sqlite3
import urllib.parse
import webbrowser
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("STOCK_OUTLOOK_DEMO_HOME") or HERE.parent / ".demo-state")
TOKEN = secrets.token_urlsafe(24)

def db():
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    c = sqlite3.connect(HOME / "demo.sqlite", timeout=15)
    c.execute("CREATE TABLE IF NOT EXISTS data (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    return c

def get(c, key, default=None):
    row = c.execute("SELECT value FROM data WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default

def put(c, key, value):
    c.execute("INSERT OR REPLACE INTO data VALUES (?,?)", (key, json.dumps(value, allow_nan=False)))

def load():
    with db() as c:
        return get(c, "snapshot"), get(c, "settings", {})

def trend(item, settings, today, history=180, horizon=60, factor=1, delay=0, detail=False):
    start = max(today-timedelta(days=history), date.fromisoformat(item["observed"]))
    daily = [item["use"].get((start+timedelta(days=i)).isoformat(),0) for i in range(max(0,(today-start).days))]
    rate = sum(daily)/len(daily) if daily else 0
    if settings.get("project_only"): rate = 0
    stock = {k:sum(x[k] for x in item["stock"] if x["factory"]) for k in ("on","reserved")}
    requests = item.get("requests", [])
    pending_issue = sum(request["qty"] for request in requests)
    free = stock["on"] - pending_issue  # Reserved is shown but not deducted
    lead = item["lead"]
    buffer = None
    if not settings.get("project_only") and lead is not None and len(daily)>=3*(lead+1) and sum(x>0 for x in daily)>=8:
        h = lead+1
        prefix = [0]
        for v in daily: prefix.append(prefix[-1]+v)
        sums = sorted(prefix[i+h]-prefix[i] for i in range(len(daily)-h+1))
        buffer = max(0,sums[math.ceil(.95*len(sums))-1]-sum(sums)/len(sums))
    threshold = settings.get("minimum")
    if threshold is None: threshold = buffer
    confirmed, expected, projects, lines = {}, {}, {}, []
    def add(bucket, day, qty):
        bucket[day] = bucket.get(day,0)+qty
    for r in item["incoming"]:
        manual = settings.get("etas",{}).get(str(r["id"]))
        eligible = r["factory"] > 0
        valid_manual = bool(manual and manual.get("signature")==r["signature"] and manual["date"]>=today.isoformat() and eligible)
        quantity = min(r["factory"], max(0,manual["qty"] - max(0,r["received"]-manual["received"]))) if valid_manual else 0
        if quantity:
            d = (date.fromisoformat(manual["date"])+timedelta(days=delay)).isoformat()
            add(confirmed,d,quantity)
            add(expected,d,quantity)
        left = quantity
        for due, amt in sorted(r["slices"],key=lambda x:(not bool(x[0]),x[0] or "")):
            covered = min(left,amt)
            left -= covered
            if due and due > today.isoformat() and amt>covered:
                add(expected,(date.fromisoformat(due)+timedelta(days=delay)).isoformat(),amt-covered)
        if detail:
            lines.append(dict(r, confirmation=manual, confirmed_qty=quantity,
                              needs_review=bool(manual and not valid_manual)))
    for p in settings.get("projects",[]):
        if p["date"]>=today.isoformat(): add(projects,p["date"],p["qty"])
    c = e = free
    zero = today.isoformat() if free<=0 else None
    short = today.isoformat() if free<0 else None
    alt = short
    points = []
    for i in range(horizon+1):
        d = (today+timedelta(days=i)).isoformat()
        demand = (rate*factor if i else 0)+projects.get(d,0)
        c -= demand
        e -= demand
        if c<=1e-8 and zero is None: zero=d
        if c < -1e-8 and short is None: short=d
        if e < -1e-8 and alt is None: alt=d
        before = c
        c += confirmed.get(d,0)
        e += expected.get(d,0)
        if detail: points.append(dict(date=d, confirmed=c, erp=e, before=before, receipts=confirmed.get(d,0), expected=expected.get(d,0), project=projects.get(d,0)))
    observed = sum(x>0 for x in daily)
    shortage_qty = max(0, -c)
    risk = ("Shortage" if short else "Depleted" if zero else "Below buffer" if threshold is not None and free<threshold else
            "Insufficient history" if (observed<8 or buffer is None) and settings.get("minimum") is None and not settings.get("project_only") else "Covered")
    purchase_requests = item.get("prs")
    result = dict(id=item["id"],non_consumable=item.get("non_consumable",False),sku=item["sku"],name=item["name"],category=item["category"],unit=item["unit"],
                  on=stock["on"],reserved=stock["reserved"],pending_issue=pending_issue,free=free,rate=rate,use_days=observed if daily else None,days=len(daily),
                  total=sum(daily) if daily else None, frequency=observed/len(daily) if daily else None,
                  observed_from=start.isoformat() if daily else None, observed_through=(today-timedelta(days=1)).isoformat() if daily else None,
                  po_count=len({r.get("po_id",r["po"]) for r in item["incoming"]}),
                  open_po_qty=sum(r["remaining"] for r in item["incoming"]),
                  pr_count=len({(r["stage"],r["document_id"]) for r in purchase_requests}) if purchase_requests is not None else None,
                  open_pr_qty=sum(r["requested"] for r in purchase_requests) if purchase_requests is not None else None,
                  zero=zero,short=short,shortage_qty=shortage_qty,alt=alt,next=min(confirmed,default=None),
                  buffer=buffer,threshold=threshold,lead=lead,lead_basis=item["lead_basis"],risk=risk,critical=settings.get("critical",False))
    if detail:
        result.update(stock=item["stock"], history=[[(start+timedelta(days=i)).isoformat(),v] for i,v in enumerate(daily)],
                      points=points,incoming=lines,prs=item.get("prs"),settings=settings,requests=requests,
                      retired_etas=sorted(set(settings.get("etas",{}))-{str(r["id"]) for r in lines}))
    return result

def seed_demo():
    from demo_data import planner_settings, snapshot

    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if get(c, "snapshot") is None:
            today = date.today()
            put(c, "snapshot", snapshot(today))
            put(c, "settings", planner_settings(today))

def quantity(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0:
        raise ValueError("Enter a nonnegative quantity.")
    return v

def dated(v):
    return date.fromisoformat(v).isoformat()

class Handler(BaseHTTPRequestHandler):
    def send(self, payload, code=200, kind="application/json", filename=None):
        data = json.dumps(payload).encode() if kind=="application/json" else payload
        self.send_response(code)
        self.send_header("Content-Type",kind)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        if filename: self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.local(): return self.send({"error":"Invalid host"},403)
        url = urllib.parse.urlsplit(self.path)
        if url.path in ("/","/app.js","/style.css"):
            name,kind = {"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/style.css":("style.css","text/css")}[url.path]
            return self.send((HERE/"web"/name).read_bytes(),kind=kind)
        if url.path=="/health": return self.send({"app":"stock-outlook-demo"})
        if url.path=="/api/status":
            return self.send({"token": TOKEN})
        snap, cfg = load()
        if not snap: return self.send({"empty":True})
        qs = urllib.parse.parse_qs(url.query)
        def param(k, default): return qs.get(k,[default])[0]
        try:
            h, n = int(param("h",180)),int(param("n",60))
            f,d = float(param("factor",1)),int(param("delay",0))
            if h not in (30,60,90,180,365) or n not in (30,60,90,120) or not 0<=f<=5 or not 0<=d<=120: raise ValueError()
        except ValueError: return self.send({"error":"Invalid scenario"},400)
        today=date.fromisoformat(snap["day"])
        if url.path=="/api/items":
            data=[trend(i,cfg.get(str(i["id"]),{}),today,h,n) for i in snap["items"]]
            order={"Shortage":0,"Depleted":1,"Below buffer":2,"Insufficient history":3,"Covered":4}
            data.sort(key=lambda x:(not x["critical"],order[x["risk"]],x["short"] or x["zero"] or "9999",x["name"]))
            return self.send(dict(stamp=snap["stamp"],items=data))
        if url.path.startswith("/api/item/"):
            item=next((i for i in snap["items"] if str(i["id"])==url.path.rsplit("/",1)[-1]),None)
            if item: return self.send(trend(item,cfg.get(str(item["id"]),{}),today,h,n,f,d,True))
        return self.send({"error":"Item not found"},404)

    def export(self):
        from excel import workbook
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=160000: raise ValueError()
            body=json.loads(self.rfile.read(size))
            ids=body["ids"]
            h,n=int(body["h"]),int(body["n"])
            if h not in (30,60,90,180,365) or n not in (30,60,90,120) or not isinstance(ids,list):
                raise ValueError()
            snap,cfg=load()
            if not snap or snap["stamp"]!=body["stamp"]:
                return self.send({"error":"Snapshot changed. Refresh the queue and export again."},409)
            by_id={i["id"]:i for i in snap["items"]}
            if len(ids)>len(by_id) or len(set(ids))!=len(ids) or any(type(i) is not int or i not in by_id for i in ids):
                raise ValueError()
            today=date.fromisoformat(snap["day"])
            queue,pos,prs=[],[],[]
            for iid in ids:
                i=by_id[iid]
                q=trend(i,cfg.get(str(iid),{}),today,h,n,detail=bool(i["incoming"]))
                queue.append({k:v for k,v in q.items() if k not in ("points","history","incoming","stock","requests","settings","prs","retired_etas")})
                common=[i["sku"],i["name"]]
                for r in q.get("incoming",[]):
                    status=("Confirm again" if r["needs_review"] else "Factory destination unverified" if not r["factory"] else
                            "Overdue / undated" if any(not due or due<=snap["day"] for due,_ in r["slices"]) else "Dated Factory receipt")
                    pos.append(common+[r["po"],r["id"],r.get("approved"),status,r["remaining"],r["factory"],r["confirmed_qty"],i["unit"]])
                for r in i.get("prs",[]):
                    prs.append(common+[r["stage"],r["ref"],r["line_id"],r.get("approved"),r["status"],r["requested"],None,i["unit"]])
            meta=[["Dataset","Synthetic demo data"],["Snapshot date",snap["stamp"]],["Usage window (days)",h],["Outlook (days)",n],
                  ["Rows exported",len(ids)]]
            meta.extend([
                ["Open PO Qty","Ordered less received across all open destinations, in the item's stock unit"],
                ["Open PR Qty","Requested quantity on open PR lines across both stages. Stages can overlap."],
            ])
            for key in ("Material view","Search","Category","Risk","Sort"):
                meta.append([key,str(body.get("view",{}).get(key,""))[:250]])
        except (KeyError,ValueError,TypeError,AttributeError):
            return self.send({"error":"Invalid export request."},400)
        data=workbook(queue,pos,prs,meta,n)
        output=HOME/"exports"
        stamp=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        filename=f"Stock-Outlook-Demo-{stamp}-{secrets.token_hex(2)}.xlsx"
        temp=output/("."+filename+".tmp")
        try:
            output.mkdir(exist_ok=True)
            with temp.open("xb") as f:
                f.write(data)
            temp.replace(output/filename)
        except OSError:
            temp.unlink(missing_ok=True)
            return self.send({"error":"Could not save the workbook in the demo exports folder."},500)
        return self.send(data,kind="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",filename=filename)

    def do_POST(self):
        if (not self.local() or self.headers.get("X-Local-Token")!=TOKEN or
            self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}"):
            return self.send({"error":"Invalid local request"},403)
        if self.path=="/api/export":
            return self.export()
        if not self.path.startswith("/api/settings/"): return self.send({"error":"Unknown action"},404)
        iid=self.path.rsplit("/",1)[-1]
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=20000: raise ValueError("Invalid input size.")
            body=json.loads(self.rfile.read(size))
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                snap=get(c,"snapshot")
                if not snap: raise ValueError("Demo snapshot unavailable.")
                item=next(i for i in snap["items"] if str(i["id"])==iid)
                cfg=get(c,"settings",{})
                s=cfg.setdefault(iid,{})
                action=body["action"]
                if action=="flags":
                    s.update(critical=bool(body["critical"]), project_only=bool(body["project_only"]),
                             minimum=quantity(body["minimum"]) if body["minimum"] is not None else None)
                elif action=="project":
                    if body.get("remove"):
                        s["projects"]=[v for v in s.get("projects",[]) if v["id"]!=body["remove"]]
                    else:
                        p=dict(date=dated(body["date"]),qty=quantity(body["qty"]),note=str(body.get("note",""))[:160])
                        if p["date"]<snap["day"] or not p["qty"] or body.get("verified") is not True:
                            raise ValueError("Verify an incremental, unreserved future need.")
                        p["id"]=secrets.token_hex(8)
                        ps=s.setdefault("projects",[])
                        if not any(all(x[k]==p[k] for k in ("date","qty","note")) for x in ps): ps.append(p)
                elif action=="eta":
                    etas=s.setdefault("etas",{})
                    if body.get("remove"): etas.pop(str(body["line"]),None)
                    else:
                        r=next(r for r in item["incoming"] if r["id"]==body["line"])
                        due,qty=dated(body["date"]),quantity(body["qty"])
                        if due<snap["day"] or not 0<qty<=r["factory"]: raise ValueError("Date or quantity falls outside the eligible Factory receipt.")
                        etas[str(r["id"])]=dict(date=due,qty=qty,signature=r["signature"],received=r["received"])
                else: raise ValueError("Unknown action.")
                put(c,"settings",cfg)
        except (KeyError, TypeError, StopIteration, ValueError) as e:
            return self.send({"error":str(e) or "Invalid input"},400)
        return self.send({"ok":True})

def demo_is_running(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/health")
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(1024)) == {"app": "stock-outlook-demo"}
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Run the offline Stock Outlook demo.")
    parser.add_argument("--port", type=int, default=4192)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as error:
        if error.errno in (errno.EADDRINUSE, 10048) and demo_is_running(args.port):
            print(f"Stock Outlook Demo is already running at {url}", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            return 0
        parser.exit(1, f"Could not start the demo on port {args.port}: {error}\n")
    with server:
        seed_demo()
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        server.serve_forever()
    return 0


if __name__=="__main__":
    raise SystemExit(main())
