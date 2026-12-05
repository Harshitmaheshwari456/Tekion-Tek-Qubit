"""
Stand-in for the dealer's DMS: price book, parts stock, and the quote "lock".

A quote is copied straight from the price book and hashed. The hash is checked
again when the customer approves, so nothing can change the numbers in between.
"""
import hashlib
import json
import uuid

TAX_RATE = 0.0825
LABOR_RATE = 165.00  # $/hr, from DMS shop settings

PRICE_BOOK: dict[str, dict] = {
    "R&R FRT PAD/RTR": {
        "parts": [("Front brake pad set (OEM)", 1, 142.50), ("Front rotor (OEM)", 2, 118.00), ("Brake hardware kit", 1, 24.90)],
        "labor_hours": 1.8,
    },
    "R&R RR PAD": {"parts": [("Rear brake pad set (OEM)", 1, 128.00), ("Brake hardware kit", 1, 24.90)], "labor_hours": 1.2},
    "4 TIRE REPL": {"parts": [("All-season tire", 4, 189.00), ("Valve stem / TPMS service", 4, 6.50)], "labor_hours": 1.0},
    "REPL BATT": {"parts": [("AGM battery (OEM)", 1, 219.00)], "labor_hours": 0.4},
    "REPL CABIN FLTR": {"parts": [("Cabin air filter", 1, 32.00)], "labor_hours": 0.2},
    "REPL ENG AIR FLTR": {"parts": [("Engine air filter", 1, 28.50)], "labor_hours": 0.2},
    "WIPER INSERTS": {"parts": [("Wiper insert set", 1, 38.00)], "labor_hours": 0.1},
}

PARTS_STOCK: dict[str, dict] = {
    "Front rotor (OEM)": {"in_stock": False, "eta_minutes": 95, "supplier": "Regional PDC"},
    "Front brake pad set (OEM)": {"in_stock": True},
    "Brake hardware kit": {"in_stock": True},
    "Rear brake pad set (OEM)": {"in_stock": True},
    "All-season tire": {"in_stock": False, "eta_minutes": 180, "supplier": "Tire warehouse"},
    "AGM battery (OEM)": {"in_stock": True},
    "Cabin air filter": {"in_stock": True},
    "Engine air filter": {"in_stock": True},
    "Wiper insert set": {"in_stock": True},
    "Valve stem / TPMS service": {"in_stock": True},
}


def build_locked_quote(op_code: str) -> dict:
    book = PRICE_BOOK[op_code]
    lines = []
    subtotal = 0.0
    for desc, qty, unit in book["parts"]:
        total = round(qty * unit, 2)
        subtotal += total
        lines.append({"kind": "part", "description": desc, "qty": qty, "unit_price": unit, "total": total, "source": "DMS"})
    labor_total = round(book["labor_hours"] * LABOR_RATE, 2)
    subtotal += labor_total
    lines.append({"kind": "labor", "description": f"Labor {book['labor_hours']} hr @ ${LABOR_RATE:.2f}", "qty": book["labor_hours"],
                  "unit_price": LABOR_RATE, "total": labor_total, "source": "DMS"})
    shop_fee = round(min(35.0, subtotal * 0.05), 2)
    lines.append({"kind": "fee", "description": "Shop supplies", "qty": 1, "unit_price": shop_fee, "total": shop_fee, "source": "DMS"})
    subtotal += shop_fee
    tax = round(subtotal * TAX_RATE, 2)
    lines.append({"kind": "tax", "description": f"Sales tax {TAX_RATE*100:.2f}%", "qty": 1, "unit_price": tax, "total": tax, "source": "DMS"})
    total = round(subtotal + tax, 2)
    quote_id = f"Q-{uuid.uuid4().hex[:8].upper()}"
    payload = json.dumps({"q": quote_id, "op": op_code, "lines": lines, "total": total}, sort_keys=True)
    locked_hash = hashlib.sha256(payload.encode()).hexdigest()[:16]
    return {"op_code": op_code, "lines": lines, "total": total, "dms_quote_id": quote_id, "locked_hash": locked_hash,
            "labor_hours": book["labor_hours"]}


def verify_quote(quote: dict) -> bool:
    payload = json.dumps({"q": quote["dms_quote_id"], "op": quote["op_code"], "lines": quote["lines"], "total": quote["total"]},
                         sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16] == quote["locked_hash"]


def parts_hold_for(op_code: str) -> dict | None:
    """Out-of-stock part with the longest ETA for this op code, or None."""
    worst = None
    for desc, _, _ in PRICE_BOOK[op_code]["parts"]:
        s = PARTS_STOCK.get(desc, {"in_stock": True})
        if not s["in_stock"] and (worst is None or s["eta_minutes"] > worst["eta_minutes"]):
            worst = {"part": desc, "eta_minutes": s["eta_minutes"], "supplier": s["supplier"]}
    return worst
