"""Synthetic fixtures for the offline Stock Outlook demo."""

from datetime import timedelta


def snapshot(today):
    def day(offset):
        return (today + timedelta(days=offset)).isoformat()

    def item(number, name, category, unit, on, *, reserved=0, usage=None,
             lead=7, observed=180, non_consumable=False):
        return {
            "id": 9000 + number,
            "sku": f"DEMO-{number:03}",
            "name": name,
            "category": category,
            "unit": unit,
            "non_consumable": non_consumable,
            "observed": day(-observed),
            "use": {day(-age): qty for age, qty in (usage or {}).items()},
            "stock": [{"id": 9901, "name": "Demo Factory", "factory": True,
                       "on": on, "reserved": reserved}],
            "lead": lead,
            "lead_basis": "Synthetic lead time" if lead is not None else "Unknown route",
            "incoming": [],
            "requests": [],
            "prs": [],
        }

    def receipt(number, due, qty):
        return {
            "id": 9100 + number, "po_id": 9200 + number, "po": f"DEMO-PO-{number:03}",
            "date": day(due), "approved": day(due - 20), "remaining": qty, "received": 0, "factory": qty,
            "slices": [[day(due), qty]], "signature": ["demo-stock-unit", [9901]],
        }

    def purchase_request(number, stage, qty):
        return {
            "stage": stage, "document_id": 9300 + number, "line_id": 9400 + number,
            "ref": f"DEMO-PR-{number:03}", "date": day(-2), "approved": day(-1), "status": "Approved",
            "requested": qty,
        }

    gloves = item(1, "Heat-resistant work gloves", "Supplies / Safety", "pairs",
                  30, reserved=6, usage={age: 6 for age in range(6, 181, 6)})
    gloves["requests"].append({"name": "DEMO-ISSUE-001", "date": day(-1),
                                "qty": 4, "state": "Approved"})
    gloves["incoming"].append(receipt(1, 14, 20))
    gloves["prs"].extend([purchase_request(1, "Purchase requisition", 18),
                           purchase_request(2, "Purchase Request", 12)])
    gloves["stock"].append({"id": 9902, "name": "Demo Service Store", "factory": False,
                            "on": 24, "reserved": 2})

    cleaner = item(2, "Water-based parts cleaner", "Supplies / Workshop", "L", 3,
                   reserved=3, usage={14: 4, 63: 2}, lead=None)
    cleaner["incoming"].append(receipt(2, -5, 15))
    pads = item(3, "Surface finishing pads", "Supplies / Abrasives", "pcs", 320,
                usage={age: 10 for age in range(10, 181, 10)})
    seals = item(4, "Pump seal kit", "Supplies / Maintenance", "kits", 8,
                 usage={8: 1}, observed=16, lead=None)
    sheet = item(5, "Aluminium panel blank", "RM / Panels", "pcs", 80,
                 reserved=12, usage={age: 3 for age in range(5, 181, 5)},
                 non_consumable=True)
    assembly = item(6, "Unpainted bracket assembly", "SFG / Assemblies", "pcs", 12,
                    non_consumable=True)
    trolley = item(7, "Workshop trolley", "FG / Equipment", "pcs", 16,
                   non_consumable=True)
    bench = item(8, "Inspection bench", "FA / Equipment", "pcs", 1,
                 non_consumable=True)
    return {"day": today.isoformat(), "stamp": today.isoformat(),
            "items": [gloves, cleaner, pads, seals, sheet, assembly, trolley, bench]}


def planner_settings(snapshot_day):
    """A fictional confirmed receipt to demonstrate the two forecast lines."""
    eta = (snapshot_day + timedelta(days=10)).isoformat()
    return {"9001": {"critical": True, "etas": {"9101": {
        "date": eta, "qty": 12, "received": 0,
        "signature": ["demo-stock-unit", [9901]],
    }}}}
