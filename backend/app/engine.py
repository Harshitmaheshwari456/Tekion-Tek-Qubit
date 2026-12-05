"""
Core of ServicePulse. Raw RO events come in, get debounced, move the RO through
customer-facing stages, and every change is broadcast to the websocket clients
and written to the audit table.

State is kept in memory (dicts) since this is a prototype; the audit log is SQLite
so we can show it survives and can be queried.
"""
import asyncio
import os
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from . import dms, qa
from .etd_model import EtdModel, RoFeatures
from .spec_matcher import SPECS, check_against_spec, explain, extract_measurements, op_code_to_plain

DEBOUNCE_SECONDS = 90          # bay/tech churn inside this window is one update
ADVISOR_GATE_DOLLARS = 500.0   # estimates above this wait for an advisor
DB_PATH = Path(os.environ.get("SERVICEPULSE_DB", Path(__file__).parent / "data" / "servicepulse.db"))

STAGE_LABELS = {
    "CHECK_IN": ("Checked in", "Registrado", "Vehicle received and keys tagged", "Vehículo recibido y llaves etiquetadas"),
    "BAY": ("In service bay", "En bahía de servicio", "Technician assigned and working", "Técnico asignado y trabajando"),
    "INSPECTION": ("Inspection", "Inspección", "Multi-point inspection in progress", "Inspección multipunto en curso"),
    "AWAITING_APPROVAL": ("Needs your review", "Requiere su revisión", "Technician found something to review", "El técnico encontró algo para revisar"),
    "PARTS_REPAIR": ("Repair in progress", "Reparación en curso", "Approved work underway", "Trabajo aprobado en marcha"),
    "QC": ("Quality check", "Control de calidad", "Final inspection and wash", "Inspección final y lavado"),
    "READY": ("Ready for pickup", "Listo para recoger", "Your vehicle is ready", "Su vehículo está listo"),
    "PICKED_UP": ("Picked up", "Recogido", "Thanks for visiting", "Gracias por su visita"),
}

EVENT_TO_STAGE = {
    "RO_OPENED": "CHECK_IN", "KEY_TAGGED": "CHECK_IN",
    "BAY_DISPATCH": "BAY", "TECH_CLOCK_IN": "BAY", "TECH_CLOCK_OUT": None,
    "MPI_MEDIA_UPLOAD": "INSPECTION", "ASR_CREATED": "AWAITING_APPROVAL",
    "PARTS_HOLD": "PARTS_REPAIR", "PARTS_ARRIVED": "PARTS_REPAIR",
    "REPAIR_START": "PARTS_REPAIR", "REPAIR_COMPLETE": "QC",
    "QC_PASS": "QC", "WASH_COMPLETE": "QC", "VEHICLE_READY": "READY", "PICKED_UP": "PICKED_UP",
    "SHOP_LOAD_CHANGED": None,
}
STAGE_INDEX = {s: i for i, s in enumerate(STAGE_LABELS)}


class Engine:
    def __init__(self):
        self.clock_offset = timedelta(0)
        self.model = EtdModel()
        self.ros: dict[str, dict] = {}
        self.shop = {"bays_total": 12, "bays_occupied": 7, "techs_on_shift": 8, "techs_available": 3}
        self.dms_online = True
        self.queued_events: list[tuple[str, str, dict]] = []
        self.advisor_inbox: list[dict] = []
        self._last_raw: dict[str, tuple[str, datetime]] = {}
        self._listeners = []
        self.gateway_log: list[dict] = []
        self._scenario_running: set[str] = set()
        self._init_db()
        self._seed()

    # demo clock: real time + whatever offset the presenter has added
    def now(self) -> datetime:
        return datetime.now().replace(microsecond=0) + self.clock_offset

    def iso(self, dt: datetime | None = None) -> str:
        return (dt or self.now()).isoformat(timespec="seconds")

    def subscribe(self, cb):
        self._listeners.append(cb)

    def unsubscribe(self, cb):
        if cb in self._listeners:
            self._listeners.remove(cb)

    async def broadcast(self, msg: dict):
        for cb in list(self._listeners):
            try:
                await cb(msg)
            except Exception:
                self.unsubscribe(cb)

    def _init_db(self):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.db.execute("DROP TABLE IF EXISTS audit")
        self.db.execute("CREATE TABLE audit (id INTEGER PRIMARY KEY AUTOINCREMENT, ro_id TEXT, at TEXT, actor TEXT, action TEXT, detail TEXT)")
        self.db.commit()

    async def log(self, ro_id: str, text: str, level: str = "ok"):
        """One line in the dealer page's gateway log. level: ok | debounced | queued | info | done"""
        entry = {"at": self.iso(), "ro_id": ro_id, "text": text, "level": level}
        self.gateway_log.insert(0, entry)
        del self.gateway_log[60:]
        await self.broadcast({"type": "gateway", "entry": entry})

    def audit(self, ro_id: str, actor: str, action: str, detail: str = ""):
        self.db.execute("INSERT INTO audit (ro_id, at, actor, action, detail) VALUES (?,?,?,?,?)", (ro_id, self.iso(), actor, action, detail))
        self.db.commit()

    def audit_log(self, ro_id: str | None = None) -> list[dict]:
        q = "SELECT id, ro_id, at, actor, action, detail FROM audit"
        args: tuple = ()
        if ro_id:
            q += " WHERE ro_id=?"
            args = (ro_id,)
        q += " ORDER BY id DESC LIMIT 200"
        return [dict(zip(["id", "ro_id", "at", "actor", "action", "detail"], r)) for r in self.db.execute(q, args)]

    def _seed(self):
        n = self.now()
        def mk(id_, token, cust, veh, concern, advisor, promise_h, labor):
            ro = {
                "id": id_, "token": token, "customer": cust, "vehicle": veh, "concern": concern, "advisor": advisor,
                "opened_at": self.iso(n), "promise_time": self.iso(n + timedelta(hours=promise_h)),
                "labor_hours_total": labor, "labor_hours_done": 0.0, "stage": "CHECK_IN",
                "timeline": [], "mpi_cards": [], "alerts": [], "chat": [], "etd": None, "parts_hold": None,
                "last_dms_sync": self.iso(n), "raw_event_count": 0, "debounced_event_count": 0,
                "shuttle_requested": False, "pay_link": None, "approval_sent_at": None,
            }
            self.ros[id_] = ro
            self._push_timeline(ro, "CHECK_IN")
            self._reassess(ro)
            self.audit(id_, "DMS", "RO_OPENED", f"{veh['display']} • {concern}")
        mk("RO-48213", "rav4-maria", {"name": "Maria Gonzalez", "phone": "+1 (512) 555-0134", "language": "en", "consent_sms": True, "quiet_hours": [21, 8]},
           {"key": "TOYOTA RAV4 2022", "display": "Toyota RAV4 XLE", "year": 2022, "vin_last6": "7K4921", "color": "Lunar Rock"},
           "Scheduled 30k service + brake noise check", "Elena M.", 4.0, 1.5)
        mk("RO-48214", "crv-david", {"name": "David Chen", "phone": "+1 (512) 555-0187", "language": "en", "consent_sms": True, "quiet_hours": [21, 8]},
           {"key": "HONDA CR-V 2021", "display": "Honda CR-V EX-L", "year": 2021, "vin_last6": "3M8810", "color": "Platinum White"},
           "Oil change + tire rotation", "Marcus T.", 2.0, 0.8)
        mk("RO-48215", "f150-priya", {"name": "Priya Nair", "phone": "+1 (512) 555-0152", "language": "es", "consent_sms": False, "quiet_hours": [21, 8]},
           {"key": "FORD F-150 2020", "display": "Ford F-150 Lariat", "year": 2020, "vin_last6": "9D2277", "color": "Antimatter Blue"},
           "Battery warning light", "Elena M.", 3.0, 1.0)

    def ro_by_token(self, token: str) -> dict | None:
        return next((r for r in self.ros.values() if r["token"] == token), None)

    def _push_timeline(self, ro: dict, stage: str, detail_en: str = "", detail_es: str = ""):
        l_en, l_es, d_en, d_es = STAGE_LABELS[stage]
        ro["stage"] = stage
        ro["timeline"].append({"stage": stage, "at": self.iso(), "label_en": l_en, "label_es": l_es,
                               "detail_en": detail_en or d_en, "detail_es": detail_es or d_es})

    def _features(self, ro: dict) -> RoFeatures:
        n = self.now()
        promise = datetime.fromisoformat(ro["promise_time"])
        pending = [c for c in ro["mpi_cards"] if c["status"] == "SENT_TO_CUSTOMER"]
        approval_wait = 0.0
        if pending and ro.get("approval_sent_at"):
            approval_wait = (n - datetime.fromisoformat(ro["approval_sent_at"])).total_seconds() / 60
        ph = ro.get("parts_hold")
        return RoFeatures(
            labor_hours_remaining=max(0.0, ro["labor_hours_total"] - ro["labor_hours_done"]),
            minutes_to_promise=(promise - n).total_seconds() / 60,
            bay_utilization=self.shop["bays_occupied"] / self.shop["bays_total"],
            tech_availability=self.shop["techs_available"] / self.shop["techs_on_shift"],
            parts_hold=1 if ph else 0,
            parts_eta_minutes=float(ph["eta_minutes"]) if ph else 0.0,
            pending_approval=1 if pending else 0,
            approval_wait_minutes=approval_wait,
            hour_of_day=n.hour + n.minute / 60,
            stage_index=STAGE_INDEX[ro["stage"]],
        )

    def _reassess(self, ro: dict):
        """Recompute the ETD and raise a delay alert if the risk got worse."""
        if ro["stage"] in ("READY", "PICKED_UP"):
            ro["etd"] = {**(ro["etd"] or {}), "risk": "ON_TRACK", "drivers": ["Vehicle is ready"], "expected_slip_minutes": 0,
                         "delay_probability": 0.0, "evaluated_at": self.iso()} if ro["etd"] else None
            return None
        prev = ro["etd"]["risk"] if ro["etd"] else "ON_TRACK"
        prev_ready = ro["etd"]["predicted_ready"] if ro["etd"] else None
        ro["etd"] = self.model.assess(self._features(ro), datetime.fromisoformat(ro["promise_time"]), self.now())
        new = ro["etd"]["risk"]
        order = ["ON_TRACK", "WATCH", "DELAY_RISK", "DELAYED"]
        if order.index(new) > order.index(prev) and new in ("DELAY_RISK", "DELAYED"):
            return self._delay_alert(ro)
        if new in ("DELAY_RISK", "DELAYED") and prev_ready:
            # already delayed and the window moved again -> update the existing alert, don't send another
            shift = abs((datetime.fromisoformat(ro["etd"]["predicted_ready"]) - datetime.fromisoformat(prev_ready)).total_seconds()) / 60
            open_alert = next((a for a in ro["alerts"] if a["kind"] == "DELAY" and not a["acknowledged"]), None)
            if open_alert and shift >= 30:
                fresh = self._delay_alert(ro, record=False)
                open_alert.update({k: fresh[k] for k in ("body_en", "body_es", "created_at")})
                open_alert["title_en"], open_alert["title_es"] = "Update: pickup window changed", "Actualización: cambió la ventana de entrega"
                self.audit(ro["id"], "ServicePulse", "ALERT_DELAY_UPDATED", f"window shifted {int(shift)} min; existing alert refreshed instead of a new SMS")
        if order.index(new) < order.index(prev) and prev in ("DELAY_RISK", "DELAYED") and new == "ON_TRACK":
            return self._alert(ro, "INFO", "Good news: back on track", "Buenas noticias: de vuelta en horario",
                               f"Your {ro['vehicle']['display']} is back on schedule for {self._fmt(ro['etd']['predicted_ready'])}.",
                               f"Su {ro['vehicle']['display']} vuelve a estar en horario para las {self._fmt(ro['etd']['predicted_ready'])}.", [])
        return None

    def _fmt(self, iso: str) -> str:
        return datetime.fromisoformat(iso).strftime("%-I:%M %p")

    def _delay_alert(self, ro: dict, record: bool = True) -> dict:
        e = ro["etd"]
        ws, we = self._fmt(e["window_start"]), self._fmt(e["window_end"])
        reason = e["drivers"][0] if e["drivers"] else "shop workload"
        return self._alert(
            ro, "DELAY", "Heads-up: pickup may run later", "Aviso: la entrega podría retrasarse",
            f"{reason}. Your updated pickup window is {ws}–{we} (about {e['expected_slip_minutes']} min later than planned). Tap to confirm or request a shuttle.",
            f"{reason}. Su nueva ventana de entrega es {ws}–{we} (unos {e['expected_slip_minutes']} min más tarde de lo previsto). Toque para confirmar o solicitar transporte.",
            ["CONFIRM", "SHUTTLE", "ASK_ADVISOR"], record=record,
        )

    def _in_quiet_hours(self, ro: dict) -> bool:
        start, end = ro["customer"]["quiet_hours"]
        h = self.now().hour
        return h >= start or h < end if start > end else start <= h < end

    def _alert(self, ro, kind, t_en, t_es, b_en, b_es, actions, record: bool = True) -> dict:
        delivery = "SENT"
        if not ro["customer"]["consent_sms"]:
            delivery = "SUPPRESSED_NO_CONSENT"  # still visible on the web page, just no SMS
        elif self._in_quiet_hours(ro) and kind != "READY":
            delivery = "QUEUED_QUIET_HOURS"
        a = {"id": uuid.uuid4().hex[:8], "kind": kind, "title_en": t_en, "title_es": t_es, "body_en": b_en, "body_es": b_es,
             "actions": actions, "created_at": self.iso(), "acknowledged": False, "customer_choice": None, "delivery": delivery}
        if record:
            ro["alerts"].insert(0, a)
            self.audit(ro["id"], "ServicePulse", f"ALERT_{kind}", f"{t_en} • delivery={delivery}")
        return a

    async def ingest(self, ro_id: str, event_type: str, payload: dict | None = None) -> dict:
        """Entry point for everything coming from the DMS / ARC side."""
        payload = payload or {}
        ro = self.ros[ro_id]
        if not self.dms_online and event_type != "SHOP_LOAD_CHANGED":
            self.queued_events.append((ro_id, event_type, payload))
            self.audit(ro_id, "Gateway", "EVENT_QUEUED", f"{event_type} queued (DMS link down)")
            await self.log(ro_id, f"{event_type} queued, DMS link down ({len(self.queued_events)} waiting)", "queued")
            await self.broadcast({"type": "shop", "shop": self.shop_state()})
            return {"status": "queued", "queue_depth": len(self.queued_events)}

        before = {"stage": ro["stage"], "alerts": len(ro["alerts"]), "cards": len(ro["mpi_cards"])}
        result = self._apply(ro, event_type, payload)
        await self.broadcast({"type": "ro", "ro": ro})
        await self.broadcast({"type": "shop", "shop": self.shop_state()})

        if result["status"] == "debounced":
            await self.log(ro_id, f"{event_type} grouped with previous bay/tech event, no customer update", "debounced")
        else:
            bits = []
            if ro["stage"] != before["stage"]:
                bits.append(f"stage -> {ro['stage']}")
            if len(ro["mpi_cards"]) > before["cards"]:
                bits.append(f"MPI card {ro['mpi_cards'][-1]['status']}")
            if len(ro["alerts"]) > before["alerts"]:
                bits.append(f"alert {ro['alerts'][0]['kind']} ({ro['alerts'][0]['delivery']})")
            if ro.get("etd"):
                bits.append(f"ETD {ro['etd']['risk']}")
            await self.log(ro_id, f"{event_type}: " + (", ".join(bits) or "no change"))
        return result

    def _apply(self, ro: dict, event_type: str, payload: dict) -> dict:
        ro["raw_event_count"] += 1
        ro["last_dms_sync"] = self.iso()
        n = self.now()

        # techs clock in/out and bays get reassigned constantly; the customer doesn't need to see that
        if event_type in ("TECH_CLOCK_IN", "TECH_CLOCK_OUT", "BAY_DISPATCH"):
            last = self._last_raw.get(ro["id"])
            self._last_raw[ro["id"]] = (event_type, n)
            if last and (n - last[1]).total_seconds() < DEBOUNCE_SECONDS and ro["stage"] == "BAY":
                ro["debounced_event_count"] += 1
                self.audit(ro["id"], "Debouncer", "EVENT_GROUPED", f"{event_type} within {DEBOUNCE_SECONDS}s of {last[0]} → no customer update")
                return {"status": "debounced"}

        self.audit(ro["id"], "DMS", event_type, str(payload) if payload else "")

        if event_type == "SHOP_LOAD_CHANGED":
            self.shop.update({k: v for k, v in payload.items() if k in self.shop})
            for r in self.ros.values():
                self._reassess(r)
            return {"status": "ok"}

        if event_type == "MPI_MEDIA_UPLOAD":
            if ro["stage"] in ("CHECK_IN",):
                self._push_timeline(ro, "BAY")
            self._push_timeline(ro, "INSPECTION")
            card = self._build_mpi_card(ro, payload)
            self._reassess(ro)
            return {"status": "ok", "card": card}

        if event_type == "PARTS_HOLD":
            ro["parts_hold"] = {"part": payload.get("part", "Ordered part"), "eta_minutes": int(payload.get("eta_minutes", 90)),
                                "supplier": payload.get("supplier", "Regional PDC"), "since": self.iso()}
            self._push_timeline(ro, "PARTS_REPAIR", f"Waiting on {ro['parts_hold']['part']} (ETA ~{ro['parts_hold']['eta_minutes']} min)",
                                f"Esperando {ro['parts_hold']['part']} (ETA ~{ro['parts_hold']['eta_minutes']} min)")
            self._reassess(ro)
            return {"status": "ok"}

        if event_type == "PARTS_ARRIVED":
            ro["parts_hold"] = None
            self._push_timeline(ro, "PARTS_REPAIR", "Parts arrived, repair resumed", "Piezas recibidas, reparación reanudada")
            self._reassess(ro)
            return {"status": "ok"}

        if event_type == "REPAIR_COMPLETE":
            ro["labor_hours_done"] = ro["labor_hours_total"]
            self._push_timeline(ro, "QC")
            self._reassess(ro)
            return {"status": "ok"}

        if event_type == "VEHICLE_READY":
            self._push_timeline(ro, "READY")
            ro["pay_link"] = f"https://pay.tekion.example/{ro['id']}"
            ro["etd"] = None
            self._alert(ro, "READY", "Your vehicle is ready", "Su vehículo está listo",
                        f"Your {ro['vehicle']['display']} is washed and ready. Pay ahead with Tekion Pay for express pickup.",
                        f"Su {ro['vehicle']['display']} está lavado y listo. Pague por adelantado con Tekion Pay para una recogida rápida.", ["PAY"])
            return {"status": "ok"}

        if event_type == "TECH_CLOCK_IN" and payload.get("hours_done") is not None:
            ro["labor_hours_done"] = float(payload["hours_done"])

        stage = EVENT_TO_STAGE.get(event_type)
        if stage and STAGE_INDEX[stage] > STAGE_INDEX[ro["stage"]]:
            self._push_timeline(ro, stage)
        self._reassess(ro)
        return {"status": "ok"}

    def _build_mpi_card(self, ro: dict, payload: dict) -> dict:
        transcript = payload.get("transcript", "")
        measurements = extract_measurements(transcript)
        checks = check_against_spec(ro["vehicle"]["key"], measurements)
        severity, en, es = explain(checks, ro["vehicle"]["display"])

        # the quote is for the worst thing found
        actionable = [c for c in checks if c["verdict"] in ("BELOW_MINIMUM", "NEAR_LIMIT")]
        op_code = actionable[0]["op_code"] if actionable else None
        quote = dms.build_locked_quote(op_code) if op_code else None

        # reasons this card has to wait for a human
        holds = []
        if any(c["verdict"] == "MISMATCH" for c in checks):
            holds.append("Measurement mismatch vs OEM spec table (possible transcription error)")
        if any(c["safety"] and c["verdict"] == "BELOW_MINIMUM" for c in checks):
            holds.append("Safety-critical finding")
        if quote and quote["total"] > ADVISOR_GATE_DOLLARS:
            holds.append(f"Estimate ${quote['total']:.2f} exceeds ${ADVISOR_GATE_DOLLARS:.0f} auto-send limit")
        if not measurements and transcript:
            holds.append("No measurements could be extracted from technician note")

        status = "BLOCKED_MISMATCH" if any("mismatch" in h.lower() for h in holds) else ("PENDING_ADVISOR" if holds else "SENT_TO_CUSTOMER")
        card = {
            "id": uuid.uuid4().hex[:8], "ro_id": ro["id"], "op_code": op_code or "MPI",
            "title": op_code_to_plain(op_code) if op_code else "Inspection complete",
            "severity": severity, "spec_checks": checks, "explanation_en": en, "explanation_es": es,
            "raw_tech_note": transcript, "raw_op_code": op_code or "MPI", "quote": quote,
            "media_url": payload.get("media_url", "tech-clip-front-brakes.mp4"), "status": status,
            "advisor_hold_reasons": holds, "advisor_name": None, "created_at": self.iso(), "decided_at": None,
            "measurements_extracted": measurements,
        }
        ro["mpi_cards"].append(card)
        self.audit(ro["id"], "SpecMatcher", "MPI_ANALYZED",
                   f"{len(measurements)} measurements • {severity} • status={status}" + (f" • holds={holds}" if holds else ""))
        if status == "SENT_TO_CUSTOMER":
            self._send_card(ro, card, actor="ServicePulse (auto, under limit)")
        return card

    def _send_card(self, ro: dict, card: dict, actor: str):
        card["status"] = "SENT_TO_CUSTOMER"
        ro["approval_sent_at"] = self.iso()
        self._push_timeline(ro, "AWAITING_APPROVAL")
        self._alert(ro, "APPROVAL_NEEDED", f"Technician found: {card['title']}", f"El técnico encontró: {card['title']}",
                    "Your technician's inspection has a recommendation for you to review and approve.",
                    "La inspección de su técnico tiene una recomendación para que revise y apruebe.", ["REVIEW"])
        self.audit(ro["id"], actor, "CARD_SENT", f"{card['title']} • DMS quote {card['quote']['dms_quote_id'] if card['quote'] else '-'}")

    async def advisor_release(self, card_id: str, advisor: str, edited_en: str | None = None) -> dict:
        ro, card = self._find_card(card_id)
        if edited_en:
            card["explanation_en"] = edited_en
            self.audit(ro["id"], advisor, "EXPLANATION_EDITED", "Advisor edited plain-language text")
        card["advisor_name"] = advisor
        self._send_card(ro, card, actor=advisor)
        self._reassess(ro)
        await self.log(ro["id"], f"advisor {advisor} released card '{card['title']}' to customer", "info")
        await self.broadcast({"type": "ro", "ro": ro})
        return card

    async def advisor_reject(self, card_id: str, advisor: str, reason: str) -> dict:
        ro, card = self._find_card(card_id)
        card["status"] = "DECLINED"
        card["advisor_name"] = advisor
        card["decided_at"] = self.iso()
        self.audit(ro["id"], advisor, "CARD_REJECTED", reason)
        await self.broadcast({"type": "ro", "ro": ro})
        return card

    def _find_card(self, card_id: str):
        for ro in self.ros.values():
            for c in ro["mpi_cards"]:
                if c["id"] == card_id:
                    return ro, c
        raise KeyError(card_id)

    async def customer_decide(self, token: str, card_id: str, decision: str) -> dict:
        ro = self.ro_by_token(token)
        _, card = self._find_card(card_id)
        if card["quote"] and not dms.verify_quote(card["quote"]):
            self.audit(ro["id"], "PriceLock", "TAMPER_DETECTED", card["quote"]["dms_quote_id"])
            raise ValueError("Quote hash mismatch")
        card["status"] = "APPROVED" if decision == "approve" else "DECLINED"
        card["decided_at"] = self.iso()
        ro["approval_sent_at"] = None
        self.audit(ro["id"], ro["customer"]["name"], f"CUSTOMER_{card['status']}",
                   f"{card['title']} • ${card['quote']['total']:.2f} • quote {card['quote']['dms_quote_id']} hash {card['quote']['locked_hash']}" if card["quote"] else card["title"])
        if card["status"] == "APPROVED" and card["quote"]:
            ro["labor_hours_total"] = round(ro["labor_hours_total"] + card["quote"]["labor_hours"], 2)
            hold = dms.parts_hold_for(card["op_code"])
            if hold:
                self._apply(ro, "PARTS_HOLD", hold)
                await self.log(ro["id"], f"customer approved {card['title']}; {hold['part']} not in stock -> PARTS_HOLD, ETD {ro['etd']['risk']}", "info")
            else:
                self._apply(ro, "REPAIR_START", {})
                await self.log(ro["id"], f"customer approved {card['title']}; parts in stock -> REPAIR_START", "info")
        else:
            self._push_timeline(ro, "PARTS_REPAIR", "Continuing with originally scheduled work", "Continuando con el trabajo programado")
            self._reassess(ro)
            await self.log(ro["id"], f"customer declined {card['title']}", "info")
        await self.broadcast({"type": "ro", "ro": ro})
        return card

    async def customer_alert_action(self, token: str, alert_id: str, action: str) -> dict:
        ro = self.ro_by_token(token)
        a = next(x for x in ro["alerts"] if x["id"] == alert_id)
        a["acknowledged"] = True
        a["customer_choice"] = action
        if action == "SHUTTLE":
            ro["shuttle_requested"] = True
            self.advisor_inbox.insert(0, {"id": uuid.uuid4().hex[:8], "ro_id": ro["id"], "at": self.iso(), "kind": "SHUTTLE",
                                          "text": f"{ro['customer']['name']} requested a shuttle after delay alert.", "resolved": False})
        if action == "ASK_ADVISOR":
            self.advisor_inbox.insert(0, {"id": uuid.uuid4().hex[:8], "ro_id": ro["id"], "at": self.iso(), "kind": "QUESTION",
                                          "text": f"{ro['customer']['name']} wants to talk about the delay.", "resolved": False})
        self.audit(ro["id"], ro["customer"]["name"], f"ALERT_{action}", a["title_en"])
        await self.broadcast({"type": "ro", "ro": ro})
        await self.broadcast({"type": "inbox", "inbox": self.advisor_inbox})
        return a

    async def customer_chat(self, token: str, text: str) -> dict:
        ro = self.ro_by_token(token)
        ro["chat"].append({"id": uuid.uuid4().hex[:8], "role": "customer", "text": text, "at": self.iso(), "handoff": False, "grounding": []})
        res = qa.answer(text, ro)
        msg = {"id": uuid.uuid4().hex[:8], "role": "assistant", "text": res["text"], "at": self.iso(), "handoff": res["handoff"], "grounding": res["grounding"]}
        ro["chat"].append(msg)
        self.audit(ro["id"], "Q&A", "HANDOFF" if res["handoff"] else "ANSWERED", f'"{text}" → {res["grounding"]}')
        if res["handoff"]:
            self.advisor_inbox.insert(0, {"id": uuid.uuid4().hex[:8], "ro_id": ro["id"], "at": self.iso(), "kind": "HANDOFF",
                                          "text": res["advisor_context"], "resolved": False})
            await self.broadcast({"type": "inbox", "inbox": self.advisor_inbox})
        await self.broadcast({"type": "ro", "ro": ro})
        return msg

    async def advisor_reply(self, ro_id: str, advisor: str, text: str, inbox_id: str | None = None) -> dict:
        ro = self.ros[ro_id]
        msg = {"id": uuid.uuid4().hex[:8], "role": "advisor", "text": text, "at": self.iso(), "handoff": False, "grounding": []}
        ro["chat"].append(msg)
        if inbox_id:
            for i in self.advisor_inbox:
                if i["id"] == inbox_id:
                    i["resolved"] = True
        self.audit(ro_id, advisor, "ADVISOR_REPLY", text)
        await self.broadcast({"type": "ro", "ro": ro})
        await self.broadcast({"type": "inbox", "inbox": self.advisor_inbox})
        return msg

    async def set_dms_online(self, online: bool):
        self.dms_online = online
        self.audit("*", "Gateway", "DMS_LINK_UP" if online else "DMS_LINK_DOWN", "")
        await self.log("*", "DMS link up" if online else "DMS link DOWN, events will be queued", "info" if online else "queued")
        if online and self.queued_events:
            replay = list(self.queued_events)
            self.queued_events.clear()
            for ro_id, et, pl in replay:
                self._apply(self.ros[ro_id], et, pl)
                self.audit(ro_id, "Gateway", "EVENT_REPLAYED", et)
                await self.log(ro_id, f"replayed {et} from queue")
            for ro in self.ros.values():
                await self.broadcast({"type": "ro", "ro": ro})
        await self.broadcast({"type": "shop", "shop": self.shop_state()})

    async def advance_clock(self, minutes: int):
        self.clock_offset += timedelta(minutes=minutes)
        self.audit("*", "DemoClock", "TIME_ADVANCED", f"+{minutes} min → {self.iso()}")
        for ro in self.ros.values():
            self._reassess(ro)
            await self.broadcast({"type": "ro", "ro": ro})
        risks = ", ".join(f"{r['id']} {r['etd']['risk']}" for r in self.ros.values() if r.get("etd"))
        await self.log("*", f"clock +{minutes} min -> {self._fmt(self.iso())}; {risks}", "info")
        await self.broadcast({"type": "shop", "shop": self.shop_state()})

    async def set_language(self, token: str, lang: str):
        ro = self.ro_by_token(token)
        ro["customer"]["language"] = lang
        self.audit(ro["id"], ro["customer"]["name"], "LANGUAGE_SET", lang)
        await self.broadcast({"type": "ro", "ro": ro})

    async def set_consent(self, token: str, consent: bool):
        ro = self.ro_by_token(token)
        ro["customer"]["consent_sms"] = consent
        self.audit(ro["id"], ro["customer"]["name"], "CONSENT_SET", str(consent))
        await self.broadcast({"type": "ro", "ro": ro})

    def shop_state(self) -> dict:
        return {**self.shop, "dms_online": self.dms_online, "queued_events": len(self.queued_events), "now": self.iso(),
                "scenarios_running": sorted(self._scenario_running),
                "clock_offset_minutes": int(self.clock_offset.total_seconds() // 60),
                "model_card": self.model.model_card()}

    def reset(self):
        self.clock_offset = timedelta(0)
        self.ros.clear()
        self.advisor_inbox.clear()
        self.queued_events.clear()
        self._last_raw.clear()
        self.gateway_log.clear()
        self._scenario_running.clear()
        self.dms_online = True
        self.shop = {"bays_total": 12, "bays_occupied": 7, "techs_on_shift": 8, "techs_available": 3}
        self.db.execute("DELETE FROM audit")
        self.db.commit()
        self._seed()

    async def run_scenario(self, ro_id: str, step_seconds: float = 2.5):
        """Plays the visit forward from wherever the RO is. We stop at the points where a
        human has to act (advisor approval, customer decision) so those can be done live."""
        ro = self.ros[ro_id]
        if ro_id in self._scenario_running:
            await self.log(ro_id, "scripted visit already running", "info")
            return
        self._scenario_running.add(ro_id)
        await self.broadcast({"type": "shop", "shop": self.shop_state()})
        try:
            stage = ro["stage"]
            if stage == "CHECK_IN":
                await self._scenario_intake(ro, step_seconds)
            elif stage in ("BAY", "INSPECTION", "AWAITING_APPROVAL"):
                card = ro["mpi_cards"][-1] if ro["mpi_cards"] else None
                if card and card["status"] in ("PENDING_ADVISOR", "BLOCKED_MISMATCH"):
                    await self.log(ro_id, "waiting on the advisor: open /advisor and decide on the card", "done")
                elif card and card["status"] == "SENT_TO_CUSTOMER":
                    await self.log(ro_id, "waiting on the customer: open the phone view and tap Approve or Not today", "done")
                else:
                    await self.log(ro_id, "nothing scripted for this point, use the event buttons", "done")
            elif stage in ("PARTS_REPAIR", "QC"):
                await self._scenario_finish(ro, step_seconds)
            else:
                await self.log(ro_id, "visit is complete. Press Reset to run it again", "done")
        finally:
            self._scenario_running.discard(ro_id)
            await self.broadcast({"type": "shop", "shop": self.shop_state()})

    async def _scenario_intake(self, ro: dict, step: float):
        ro_id = ro["id"]
        await self.log(ro_id, "scripted visit started", "info")
        await self.ingest(ro_id, "KEY_TAGGED")
        await asyncio.sleep(step)
        await self.ingest(ro_id, "BAY_DISPATCH", {"bay": 4, "tech": "J. Alvarez"})
        await asyncio.sleep(step / 2)
        # these three should get debounced
        await self.ingest(ro_id, "TECH_CLOCK_IN")
        await self.ingest(ro_id, "TECH_CLOCK_OUT")
        await self.ingest(ro_id, "BAY_DISPATCH", {"bay": 6})
        await asyncio.sleep(step)

        # rotor thickness differs per make, so read a "fine" value off this vehicle's spec table
        spec = SPECS[ro["vehicle"]["key"]]
        rotor_ok = round(spec["rotor_front"]["monitor"] + 0.3, 1)
        transcript = (f"Okay, front pads are at 2 millimeters, rotors measure {rotor_ok} millimeters, "
                      "tires at 6 thirty-seconds all around, battery tested 82 percent. Recommend front pads and rotors.")
        await self.ingest(ro_id, "MPI_MEDIA_UPLOAD", {"transcript": transcript, "media_url": "tech-clip-front-brakes.mp4"})

        card = ro["mpi_cards"][-1]
        if card["status"] == "PENDING_ADVISOR":
            nxt = "card is waiting in the Advisor queue -> /advisor, Approve & send. Then approve on the phone and press Continue"
        elif card["status"] == "BLOCKED_MISMATCH":
            nxt = "card blocked for a spec mismatch -> see /advisor"
        else:
            nxt = "card went straight to the customer -> approve on the phone, then press Continue"
        await self.log(ro_id, f"intake done. {nxt}", "done")

    async def _scenario_finish(self, ro: dict, step: float):
        ro_id = ro["id"]
        await self.log(ro_id, "continuing scripted visit", "info")
        if ro["stage"] == "PARTS_REPAIR":
            if ro["parts_hold"]:
                await self.ingest(ro_id, "PARTS_ARRIVED")
                await asyncio.sleep(step)
            await self.ingest(ro_id, "REPAIR_COMPLETE")
            await asyncio.sleep(step)
        await self.ingest(ro_id, "QC_PASS")
        await asyncio.sleep(step / 2)
        await self.ingest(ro_id, "WASH_COMPLETE")
        await asyncio.sleep(step / 2)
        await self.ingest(ro_id, "VEHICLE_READY")
        await self.log(ro_id, "visit complete, vehicle is ready. Press Reset to start over", "done")
