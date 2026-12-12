"""Reference rule for historical consumption: what leaves the Factory, less returns.

The offline demo does not call this; its usage is synthetic. Use it when building the Odoo reader.
`moves` are done `stock.move` rows as returned by search_read, with UTC dates and [id, name] relations.
`items` is keyed by variant ID and `locations` by location ID. `factory(location_id)` says whether a
location is the Factory or one of its descendants. `convert(variant_id, uom, qty)` returns stock units.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

BUSINESS_TZ = timezone(timedelta(hours=6))


def key(x): return x[0] if x else None


def day(x):
    return datetime.fromisoformat(x + "+00:00").astimezone(BUSINESS_TZ).date().isoformat()


def consumption(moves,items,locations,factory,convert):
    """Net daily quantity leaving the Factory: {product: {day: qty}}.

    Counts every done move out of Factory (and its sub-locations) to anywhere else, less returns.
    Ignored: inventory adjustments, and purchase returns to vendors (and their replacements).
    A return linked to its original issue reduces that issue. An unlinked transfer back reduces the
    latest earlier issues of the same product to the place it came from.
    """
    def place(i): return locations.get(i,{})
    def adjustment(r): return r["is_inventory"] or any(
        (place(key(r[f])).get("complete_name") or "").endswith("/Inventory adjustment") for f in ("location_id","location_dest_id"))
    rows=[]
    for r in moves:
        pid,a,b=key(r["product_id"]),key(r["location_id"]),key(r["location_dest_id"])
        if pid in items and factory(a)!=factory(b) and not adjustment(r): rows.append((r["date"],r["id"],r,pid,a,b))
    rows.sort(key=lambda x:x[:2])
    issues,by_place,loose={},defaultdict(list),[]
    for when,mid,r,pid,a,b in rows:
        if factory(a) and place(b).get("usage")!="supplier":
            issues[mid]=dict(pid=pid,when=when,day=day(when),left=convert(pid,r["product_uom"],r["quantity"]))
            by_place[pid,b].append(issues[mid])
    for when,mid,r,pid,a,b in rows:
        if factory(a) or place(a).get("usage") in ("supplier","production"): continue
        qty=convert(pid,r["product_uom"],r["quantity"])
        if r["origin_returned_move_id"]:
            issue=issues.get(key(r["origin_returned_move_id"]))  # None: issued before the window
            if issue: issue["left"]=max(0,issue["left"]-qty)
        else: loose.append((pid,a,when,qty))
    for pid,a,when,qty in loose:
        for issue in reversed(by_place[pid,a]):
            if issue["when"]>when: continue
            taken=min(qty,issue["left"]); issue["left"]-=taken; qty-=taken
            if qty<=0: break
    out=defaultdict(dict)
    for issue in issues.values():
        if issue["left"]>1e-9: out[issue["pid"]][issue["day"]]=out[issue["pid"]].get(issue["day"],0)+issue["left"]
    return out
