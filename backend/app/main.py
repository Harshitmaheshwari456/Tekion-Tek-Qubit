"""HTTP + websocket API. Three groups of routes: customer (/api/c, token based),
dealer simulator (/api/dealer) and advisor (/api/advisor)."""
import asyncio
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .engine import Engine
from .spec_matcher import check_against_spec, extract_measurements, explain

app = FastAPI(title="ServicePulse API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
engine = Engine()


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    queue: asyncio.Queue = asyncio.Queue()

    async def cb(msg: dict):
        await queue.put(msg)

    engine.subscribe(cb)
    try:
        await websocket.send_json({"type": "snapshot", "ros": list(engine.ros.values()), "shop": engine.shop_state(),
                                   "inbox": engine.advisor_inbox, "gateway": engine.gateway_log})
        while True:
            msg = await queue.get()
            await websocket.send_json(msg)
    except WebSocketDisconnect:
        pass
    finally:
        engine.unsubscribe(cb)


# ---- customer side (token from the SMS link) ----
@app.get("/api/c/{token}")
def customer_view(token: str):
    ro = engine.ro_by_token(token)
    if not ro:
        raise HTTPException(404, "Link expired or invalid")
    return ro


class Decision(BaseModel):
    decision: str  # approve | decline


@app.post("/api/c/{token}/cards/{card_id}/decide")
async def decide(token: str, card_id: str, body: Decision):
    try:
        return await engine.customer_decide(token, card_id, body.decision)
    except ValueError as e:
        raise HTTPException(409, str(e))


class AlertAction(BaseModel):
    action: str


@app.post("/api/c/{token}/alerts/{alert_id}/act")
async def alert_act(token: str, alert_id: str, body: AlertAction):
    return await engine.customer_alert_action(token, alert_id, body.action)


class Chat(BaseModel):
    text: str


@app.post("/api/c/{token}/chat")
async def chat(token: str, body: Chat):
    return await engine.customer_chat(token, body.text)


class Lang(BaseModel):
    language: str


@app.post("/api/c/{token}/language")
async def language(token: str, body: Lang):
    await engine.set_language(token, body.language)
    return {"ok": True}


class Consent(BaseModel):
    consent_sms: bool


@app.post("/api/c/{token}/consent")
async def consent(token: str, body: Consent):
    await engine.set_consent(token, body.consent_sms)
    return {"ok": True}


# ---- dealer simulator (stands in for ARC / DMS webhooks) ----
class Event(BaseModel):
    type: str
    payload: Optional[dict] = None


@app.get("/api/dealer/ros")
def ros():
    return list(engine.ros.values())


@app.post("/api/dealer/ros/{ro_id}/events")
async def event(ro_id: str, body: Event):
    if ro_id not in engine.ros:
        raise HTTPException(404)
    return await engine.ingest(ro_id, body.type, body.payload)


class ShopLoad(BaseModel):
    bays_occupied: Optional[int] = None
    techs_available: Optional[int] = None


@app.post("/api/dealer/shop-load")
async def shop_load(body: ShopLoad):
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    return await engine.ingest(next(iter(engine.ros)), "SHOP_LOAD_CHANGED", payload)


@app.post("/api/dealer/dms/{state}")
async def dms(state: str):
    await engine.set_dms_online(state == "online")
    return engine.shop_state()


@app.post("/api/dealer/clock/advance/{minutes}")
async def clock(minutes: int):
    await engine.advance_clock(minutes)
    return engine.shop_state()


@app.post("/api/dealer/scenario/{ro_id}")
async def scenario(ro_id: str):
    asyncio.create_task(engine.run_scenario(ro_id))
    return {"ok": True}


@app.post("/api/dealer/reset")
async def reset():
    engine.reset()
    for ro in engine.ros.values():
        await engine.broadcast({"type": "ro", "ro": ro})
    await engine.broadcast({"type": "shop", "shop": engine.shop_state()})
    await engine.broadcast({"type": "inbox", "inbox": engine.advisor_inbox})
    await engine.broadcast({"type": "gateway_reset"})
    await engine.log("*", "reset to starting state", "info")
    return {"ok": True}


class Analyze(BaseModel):
    vehicle_key: str
    transcript: str


@app.post("/api/dealer/analyze")
def analyze(body: Analyze):
    """Preview what the spec matcher would do with a transcript, without creating a card."""
    m = extract_measurements(body.transcript)
    checks = check_against_spec(body.vehicle_key, m)
    sev, en, es = explain(checks, body.vehicle_key)
    return {"measurements": m, "checks": checks, "severity": sev, "explanation_en": en, "explanation_es": es}


# ---- advisor ----
class Release(BaseModel):
    advisor: str = "Elena M."
    edited_en: Optional[str] = None


@app.post("/api/advisor/cards/{card_id}/release")
async def release(card_id: str, body: Release):
    try:
        return await engine.advisor_release(card_id, body.advisor, body.edited_en)
    except KeyError:
        raise HTTPException(404)


class Reject(BaseModel):
    advisor: str = "Elena M."
    reason: str = "Needs re-measurement"


@app.post("/api/advisor/cards/{card_id}/reject")
async def reject(card_id: str, body: Reject):
    return await engine.advisor_reject(card_id, body.advisor, body.reason)


class Reply(BaseModel):
    advisor: str = "Elena M."
    text: str
    inbox_id: Optional[str] = None


@app.post("/api/advisor/ros/{ro_id}/reply")
async def reply(ro_id: str, body: Reply):
    return await engine.advisor_reply(ro_id, body.advisor, body.text, body.inbox_id)


@app.get("/api/advisor/inbox")
def inbox():
    return engine.advisor_inbox


@app.get("/api/advisor/audit")
def audit(ro_id: Optional[str] = None):
    return engine.audit_log(ro_id)


@app.get("/api/health")
def health():
    return {"ok": True, "model": engine.model.model_card()}
