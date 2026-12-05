"""
Runs one full visit through the API without the browser.
    cd backend && .venv/bin/python test_flow.py
"""
import os
import tempfile

os.environ["SERVICEPULSE_DB"] = os.path.join(tempfile.gettempdir(), "servicepulse-test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

c = TestClient(app)
RO, TOK = "RO-48213", "rav4-maria"

TRANSCRIPT = ("Okay, front pads are at 2 millimeters, rotors measure 26.8 millimeters, "
              "tires at 6 thirty-seconds all around, battery tested 82 percent. Recommend front pads and rotors.")


def event(t, payload=None):
    r = c.post(f"/api/dealer/ros/{RO}/events", json={"type": t, "payload": payload})
    assert r.status_code == 200, r.text
    return r.json()


def customer():
    return c.get(f"/api/c/{TOK}").json()


print("model accuracy:", c.get("/api/health").json()["model"]["holdout_accuracy"])
ro = customer()
print("start:", ro["stage"], ro["etd"]["risk"])

# check-in -> bay, with some noisy clock events that should be debounced
event("KEY_TAGGED")
event("BAY_DISPATCH", {"bay": 4})
event("TECH_CLOCK_IN")
event("TECH_CLOCK_OUT")
event("BAY_DISPATCH", {"bay": 6})
ro = customer()
print(f"after bay: stage={ro['stage']} raw={ro['raw_event_count']} debounced={ro['debounced_event_count']}")
assert ro["debounced_event_count"] == 3

# MPI upload -> should be held for the advisor (over $500)
card = event("MPI_MEDIA_UPLOAD", {"transcript": TRANSCRIPT})["card"]
print("card:", card["title"], card["severity"], card["status"], card["advisor_hold_reasons"])
for s in card["spec_checks"]:
    print(f"   {s['label']}: {s['value']}{s['unit']} -> {s['verdict']}")
print("   quote:", card["quote"]["total"], card["quote"]["dms_quote_id"])
assert card["status"] == "PENDING_ADVISOR"
assert any(s["component"] == "rotor_front" and s["value"] == 26.8 for s in card["spec_checks"])

r = c.post(f"/api/advisor/cards/{card['id']}/release", json={"advisor": "Elena M."}).json()
assert r["status"] == "SENT_TO_CUSTOMER"
ro = customer()
print("after release:", ro["stage"], [a["kind"] for a in ro["alerts"]])

# Q&A: three should be answered, the discount one should go to the advisor
questions = [
    "Is this urgent for safety today?",
    "Will my car be ready before 5?",
    "Can you give me a discount on the rotors?",
    "what does R&R mean",
]
for q in questions:
    a = c.post(f"/api/c/{TOK}/chat", json={"text": q}).json()
    print(f"Q: {q}\n   {'HANDOFF' if a['handoff'] else 'answered'}: {a['text'][:100]}")
assert len(c.get("/api/advisor/inbox").json()) == 1

# customer approves; rotor is out of stock so a parts hold starts and the ETD should flip
r = c.post(f"/api/c/{TOK}/cards/{card['id']}/decide", json={"decision": "approve"}).json()
assert r["status"] == "APPROVED"
ro = customer()
print("after approve:", ro["stage"], ro["parts_hold"] and ro["parts_hold"]["part"], ro["etd"]["risk"], ro["etd"]["drivers"])

c.post("/api/dealer/shop-load", json={"bays_occupied": 12, "techs_available": 0})
c.post("/api/dealer/clock/advance/120")
ro = customer()
print("after load + 120 min:", ro["etd"]["risk"], "slip", ro["etd"]["expected_slip_minutes"], [a["kind"] for a in ro["alerts"]])
assert ro["etd"]["risk"] in ("DELAY_RISK", "DELAYED"), ro["etd"]
delay = next(a for a in ro["alerts"] if a["kind"] == "DELAY")
c.post(f"/api/c/{TOK}/alerts/{delay['id']}/act", json={"action": "SHUTTLE"})

# DMS link down: the event should queue and replay on reconnect
c.post("/api/dealer/dms/offline")
print("while offline:", event("PARTS_ARRIVED"))
c.post("/api/dealer/dms/online")
ro = customer()
assert ro["parts_hold"] is None
print("after reconnect: parts hold cleared, stage", ro["stage"])

event("REPAIR_COMPLETE")
event("QC_PASS")
event("VEHICLE_READY")
ro = customer()
assert ro["stage"] == "READY"
print("final:", ro["stage"], ro["pay_link"])

audit = c.get("/api/advisor/audit", params={"ro_id": RO}).json()
print(f"\n{len(audit)} audit rows, latest:")
for a in audit[:6]:
    print(f"   {a['actor']:<14} {a['action']:<18} {a['detail'][:60]}")
print("\nall checks passed")
