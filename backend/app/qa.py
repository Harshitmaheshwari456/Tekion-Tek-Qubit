"""
Customer Q&A. Simple keyword intent matching, answers built only from RO data.
Anything about price/scope/warranty/complaints goes to the advisor instead.

We kept this rule-based on purpose: it runs offline and we can show exactly
which data each answer came from (the "grounding" list).
"""
import re
from datetime import datetime

HANDOFF_PATTERNS = [
    r"\b(price|cost|how much|cheaper|discount|coupon|expensive|afford|pay less|negotiat)",
    r"\b(warranty|covered|recall)\b",
    r"\b(cancel|skip|don'?t do|only do|just do|instead|change the|add on|also do)\b",
    r"\b(angry|upset|complain|manager|refund|ridiculous|unacceptable)\b",
    r"\b(loaner|rental)\b",
]

TIMING_PATTERNS = [r"\b(when|ready|how long|time|eta|done|finish|pick ?up|leave work|today|tonight|late)\b"]
STATUS_PATTERNS = [r"\b(status|where|what'?s happening|progress|working on|started|bay|technician|tech)\b"]
TERM_PATTERNS = [r"\b(what (is|are|does)|mean|explain|pads?|rotors?|tread|mpi|op.?code|r&r|asr)\b"]
SAFETY_PATTERNS = [r"\b(safe|urgent|wait|can it wait|dangerous|risk|drive)\b"]
SHUTTLE_PATTERNS = [r"\b(shuttle|ride|lyft|uber|drop me|pick me)\b"]
STAGE_PLAIN = {
    "CHECK_IN": ("checked in and waiting for a bay", "registrado y esperando una bahía"),
    "BAY": ("in a service bay with a technician", "en una bahía de servicio con un técnico"),
    "INSPECTION": ("being inspected", "en inspección"),
    "AWAITING_APPROVAL": ("waiting on your approval for recommended work", "esperando su aprobación para el trabajo recomendado"),
    "PARTS_REPAIR": ("being repaired", "en reparación"),
    "QC": ("in final quality check and wash", "en control de calidad final y lavado"),
    "READY": ("ready for pickup", "listo para recoger"),
    "PICKED_UP": ("picked up", "recogido"),
}


def _fmt(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%-I:%M %p")
    except Exception:
        return iso


def _match(patterns, text) -> bool:
    return any(re.search(p, text, re.I) for p in patterns)


def answer(question: str, ro: dict) -> dict:
    q = question.strip()
    lang = ro["customer"]["language"]
    es = lang == "es"
    grounding: list[str] = []

    if _match(HANDOFF_PATTERNS, q):
        ctx = _advisor_context(q, ro)
        adv = ro["advisor"].rstrip(".")
        text = (f"Esa es una buena pregunta para su asesor ({adv}). Le he pasado su pregunta junto con el contexto de su orden; le responderá aquí en breve."
                if es else
                f"That's a question for your advisor ({adv}). I've passed it along with your repair-order context, and they'll reply right here shortly.")
        return {"text": text, "handoff": True, "grounding": ["policy: pricing/scope questions route to advisor"], "advisor_context": ctx}

    etd = ro.get("etd") or {}
    stage = ro["stage"]

    if _match(SHUTTLE_PATTERNS, q):
        grounding.append("dealer: shuttle service available 8am–6pm")
        text = ("Sí, el servicio de transporte está disponible de 8 a.m. a 6 p.m. Toque 'Solicitar transporte' en su alerta o avíseme y lo organizo."
                if es else "Yes, the courtesy shuttle runs 8am–6pm. Tap 'Request shuttle' on your alert, or tell me and I'll arrange it.")
        return {"text": text, "handoff": False, "grounding": grounding, "advisor_context": None}

    if _match(SAFETY_PATTERNS, q) and ro.get("mpi_cards"):
        card = next((c for c in ro["mpi_cards"] if c["status"] in ("SENT_TO_CUSTOMER", "APPROVED", "DECLINED")), None)
        if card:
            crit = [c for c in card["spec_checks"] if c["verdict"] == "BELOW_MINIMUM"]
            near = [c for c in card["spec_checks"] if c["verdict"] == "NEAR_LIMIT"]
            grounding += [f"spec: {c['label']} {c['value']}{c['unit']} vs min {c['min_spec']}{c['unit']}" for c in crit + near]
            if crit:
                text = (f"Según la tabla de especificaciones del fabricante, {crit[0]['label'].lower()} están en o por debajo del mínimo de fábrica ({crit[0]['min_spec']}{crit[0]['unit']}). Eso se considera un tema de seguridad, así que no recomendamos esperar."
                        if es else
                        f"Based on the manufacturer's spec table, your {crit[0]['label'].lower()} are at or below the factory minimum ({crit[0]['min_spec']}{crit[0]['unit']}). That is treated as a safety item, so we don't recommend waiting.")
            elif near:
                text = (f"{near[0]['label']} están a {near[0]['value']}{near[0]['unit']}; el mínimo de fábrica es {near[0]['min_spec']}{near[0]['unit']}. No es inseguro hoy, pero está cerca del límite; hacerlo ahora evita otro viaje."
                        if es else
                        f"Your {near[0]['label'].lower()} measure {near[0]['value']}{near[0]['unit']}; the factory minimum is {near[0]['min_spec']}{near[0]['unit']}. It isn't unsafe today, but it's close to the limit, so doing it now saves another trip.")
            else:
                text = "Nada en la inspección de hoy fue marcado como un problema de seguridad." if es else "Nothing in today's inspection was flagged as a safety concern."
            return {"text": text, "handoff": False, "grounding": grounding, "advisor_context": None}

    if _match(TIMING_PATTERNS, q):
        if stage == "READY":
            text = "¡Su vehículo ya está listo para recoger!" if es else "Your vehicle is ready for pickup now!"
        elif etd:
            grounding.append(f"etd: {etd['risk']} p={etd['delay_probability']} window {etd['window_start']}–{etd['window_end']}")
            ws, we = _fmt(etd["window_start"]), _fmt(etd["window_end"])
            if etd["risk"] in ("DELAY_RISK", "DELAYED"):
                drv = etd["drivers"][0] if etd["drivers"] else ""
                text = (f"Su ventana de entrega actualizada es {ws}–{we}. Motivo principal: {drv}. Le avisaré en cuanto cambie."
                        if es else f"Your updated pickup window is {ws}–{we}. Main reason: {drv}. I'll update you the moment it changes.")
            else:
                text = (f"Vamos según lo previsto. Ventana de entrega estimada: {ws}–{we}."
                        if es else f"You're on track. Estimated ready window: {ws}–{we}.")
        else:
            text = f"Hora prometida: {_fmt(ro['promise_time'])}." if es else f"Promised time: {_fmt(ro['promise_time'])}."
        return {"text": text, "handoff": False, "grounding": grounding, "advisor_context": None}

    if _match(STATUS_PATTERNS, q):
        s_en, s_es = STAGE_PLAIN[stage]
        grounding.append(f"ro.stage={stage} last_dms_sync={ro['last_dms_sync']}")
        text = (f"Ahora mismo su {ro['vehicle']['display']} está {s_es}. Última actualización del taller: {_fmt(ro['last_dms_sync'])}."
                if es else f"Right now your {ro['vehicle']['display']} is {s_en}. Last shop update: {_fmt(ro['last_dms_sync'])}.")
        return {"text": text, "handoff": False, "grounding": grounding, "advisor_context": None}

    if _match(TERM_PATTERNS, q):
        glossary = {
            "pad": ("Brake pads are the friction material that presses on the rotor to stop the car. They wear down over time and are measured in millimeters.",
                    "Las pastillas de freno son el material de fricción que presiona el disco para detener el auto. Se desgastan con el tiempo y se miden en milímetros."),
            "rotor": ("Rotors are the metal discs the brake pads squeeze. If pads wear too thin, rotors get damaged.",
                      "Los discos son las piezas metálicas que las pastillas aprietan. Si las pastillas se desgastan demasiado, los discos se dañan."),
            "tread": ("Tread depth is how deep the grooves on your tire are, measured in 32nds of an inch. Deeper tread grips better in rain.",
                      "La profundidad de la banda de rodadura son las ranuras de la llanta, medidas en 32avos de pulgada."),
            "mpi": ("MPI means Multi-Point Inspection: a checklist the technician goes through on every visit.",
                    "MPI significa Inspección Multipunto: una lista que el técnico revisa en cada visita."),
            "r&r": ("'R&R' is shop shorthand for 'Remove and Replace'.", "'R&R' es la abreviatura del taller para 'Quitar y Reemplazar'."),
            "asr": ("ASR means Additional Service Request: work the technician found that wasn't part of your original appointment.",
                    "ASR significa Solicitud de Servicio Adicional: trabajo que el técnico encontró y que no formaba parte de su cita."),
        }
        for k, (en, es_) in glossary.items():
            if k in q.lower():
                grounding.append(f"glossary: {k}")
                return {"text": es_ if es else en, "handoff": False, "grounding": grounding, "advisor_context": None}

    text = ("Puedo ayudarle con el estado, los horarios y explicar los hallazgos de la inspección. Para precios o cambios en el trabajo, lo conecto con su asesor. ¿Qué le gustaría saber?"
            if es else "I can help with status, timing, and explaining inspection findings. For pricing or changes to the work, I'll connect you with your advisor. What would you like to know?")
    return {"text": text, "handoff": False, "grounding": ["fallback"], "advisor_context": None}


def _advisor_context(question: str, ro: dict) -> str:
    etd = ro.get("etd") or {}
    open_cards = [c for c in ro.get("mpi_cards", []) if c["status"] == "SENT_TO_CUSTOMER"]
    bits = [f"RO {ro['id']} • {ro['vehicle']['display']} • stage {ro['stage']}"]
    if etd:
        bits.append(f"ETD {etd['risk']} (p={etd['delay_probability']})")
    if open_cards:
        bits.append(f"Open estimate: {open_cards[0]['title']} ${open_cards[0]['quote']['total']:.2f}")
    bits.append(f'Customer asked: "{question}"')
    return " • ".join(bits)
