"""
Takes the technician's transcript, pulls out measurements, checks them against the
OEM spec table and writes the customer-facing explanation (EN + ES).

The explainer never talks about money. Prices only come from dms.py.
"""
import json
import re
from pathlib import Path

# oem_specs.json: per vehicle, per component -> min (replace now), monitor (replace soon),
# new (factory value, used to catch impossible readings), safety flag, DMS op code.
SPECS: dict = json.loads((Path(__file__).parent / "data" / "oem_specs.json").read_text())

# things a tech might say -> component key
COMPONENT_PATTERNS = [
    (r"\b(front|frt|fr)\b[^.,;]{0,25}\b(pads?|brake pads?)\b", "pad_front"),
    (r"\b(pads?)\b[^.,;]{0,15}\b(front|frt)\b", "pad_front"),
    (r"\b(rear|rr)\b[^.,;]{0,25}\b(pads?|brake pads?)\b", "pad_rear"),
    (r"\b(pads?)\b[^.,;]{0,15}\b(rear|rr)\b", "pad_rear"),
    (r"\b(rotors?|discs?)\b", "rotor_front"),
    (r"\b(tires?|tyres?|tread)\b", "tire_tread"),
    (r"\b(battery|batt)\b", "battery"),
    (r"\b(cabin)\b[^.,;]{0,15}\b(filter)\b", "cabin_filter"),
    (r"\b(engine|air)\b[^.,;]{0,15}\b(filter)\b", "engine_filter"),
    (r"\b(wipers?|wiper blades?|blades?)\b", "wiper"),
]

NUMBER_RE = re.compile(
    r"(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>mm|millimet(?:er|re)s?|/32|thirty.?seconds?|32nds?|percent|%|cca)?",
    re.IGNORECASE,
)

UNIT_MAP = {
    "mm": "mm", "millimeter": "mm", "millimeters": "mm", "millimetre": "mm", "millimetres": "mm",
    "/32": '/32"', "thirty-seconds": '/32"', "thirty seconds": '/32"', "32nds": '/32"', "32nd": '/32"',
    "percent": "%", "%": "%", "cca": "% CCA",
}


def extract_measurements(transcript: str) -> list[dict]:
    """Split the transcript into clauses, look for a component word and the first number after it."""
    out = []
    # don't split inside decimals like 26.8
    clauses = re.split(r"(?<!\d)[.](?!\d)|[.](?=\s|$)|[,;]|\band\b|\bthen\b", transcript, flags=re.IGNORECASE)
    for clause in clauses:
        c = clause.strip()
        if not c:
            continue
        comp = None
        comp_end = 0
        for pat, key in COMPONENT_PATTERNS:
            m = re.search(pat, c, re.IGNORECASE)
            if m:
                comp = key
                comp_end = m.end()
                break
        if not comp:
            continue
        m = NUMBER_RE.search(c, comp_end) or NUMBER_RE.search(c)
        if not m:
            continue
        val = float(m.group("val"))
        unit_raw = (m.group("unit") or "").lower()
        unit = UNIT_MAP.get(unit_raw, None)
        position = None
        pm = re.search(r"\b(front[- ]?left|front[- ]?right|rear[- ]?left|rear[- ]?right|lf|rf|lr|rr|fl|fr|rl)\b", c, re.I)
        if pm:
            position = pm.group(1).lower()
        out.append({"component": comp, "value": val, "unit": unit, "position": position, "clause": c})
    return out


def check_against_spec(vehicle_key: str, measurements: list[dict]) -> list[dict]:
    table = SPECS.get(vehicle_key) or next(iter(SPECS.values()))
    checks = []
    for m in measurements:
        spec = table.get(m["component"])
        if not spec:
            continue
        unit = m["unit"] or spec["unit"]
        val = m["value"]
        verdict = "OK"
        note = ""
        if unit != spec["unit"] and not (unit == "%" and spec["unit"].startswith("%")):
            verdict = "MISMATCH"
            note = f"Unit '{unit}' does not match spec unit '{spec['unit']}'."
        elif val < 0 or val > spec["new"] * 1.05:
            verdict = "MISMATCH"
            note = f"Reading {val}{spec['unit']} exceeds factory-new value {spec['new']}{spec['unit']}; likely transcription error."
        elif val <= spec["min"]:
            verdict = "BELOW_MINIMUM"
            note = f"At or below OEM minimum of {spec['min']}{spec['unit']}."
        elif val <= spec["monitor"]:
            verdict = "NEAR_LIMIT"
            note = f"Within OEM 'replace soon' band ({spec['min']}–{spec['monitor']}{spec['unit']})."
        else:
            note = f"Within OEM normal range (minimum {spec['min']}{spec['unit']})."
        span = max(spec["new"] - spec["min"], 1e-6)
        pct_life = max(0.0, min(100.0, (val - spec["min"]) / span * 100))
        checks.append({
            "component": m["component"],
            "label": spec["label"],
            "value": val,
            "unit": spec["unit"],
            "min_spec": spec["min"],
            "monitor_spec": spec["monitor"],
            "new_spec": spec["new"],
            "verdict": verdict,
            "safety": spec["safety"],
            "pct_life": round(pct_life, 1),
            "note": note,
            "op_code": spec["op_code"],
        })
    return checks


# one line of "why it matters" per component
_WHY = {
    "pad_front": ("Worn pads reduce stopping power and can damage the rotors, which costs more later.",
                  "Las pastillas desgastadas reducen la capacidad de frenado y pueden dañar los discos, lo que cuesta más después."),
    "pad_rear": ("Worn rear pads make braking uneven and can score the rotors.",
                 "Las pastillas traseras desgastadas hacen que el frenado sea desigual y pueden rayar los discos."),
    "rotor_front": ("Thin rotors can overheat and cause vibration when braking.",
                    "Los discos delgados pueden sobrecalentarse y causar vibración al frenar."),
    "tire_tread": ("Low tread means longer stopping distances, especially in rain.",
                   "Poca banda de rodadura significa distancias de frenado más largas, sobre todo con lluvia."),
    "battery": ("A weak battery is the most common reason a car won't start on a cold morning.",
                "Una batería débil es la causa más común de que el auto no arranque en una mañana fría."),
    "cabin_filter": ("A clogged cabin filter reduces airflow and lets dust and pollen into the cabin.",
                     "Un filtro de cabina obstruido reduce el flujo de aire y deja pasar polvo y polen."),
    "engine_filter": ("A dirty engine filter slightly lowers fuel economy and power.",
                      "Un filtro de motor sucio reduce ligeramente el rendimiento de combustible y la potencia."),
    "wiper": ("Streaking wipers reduce visibility in rain.",
              "Los limpiaparabrisas que dejan rayas reducen la visibilidad bajo la lluvia."),
}


def explain(checks: list[dict], vehicle_display: str):
    """Returns (severity, text_en, text_es)."""
    if not checks:
        return "INFO", "Your technician completed the inspection with no concerns noted.", \
               "Su técnico completó la inspección sin observaciones."

    worst = max(checks, key=lambda c: {"MISMATCH": 4, "BELOW_MINIMUM": 3, "NEAR_LIMIT": 2, "OK": 1}[c["verdict"]])
    if worst["verdict"] == "BELOW_MINIMUM":
        severity = "CRITICAL"
    elif worst["verdict"] == "NEAR_LIMIT":
        severity = "RECOMMENDED"
    else:
        severity = "INFO"

    en_parts, es_parts = [], []
    ok_en, ok_es = [], []
    for c in checks:
        why_en, why_es = _WHY.get(c["component"], ("", ""))
        label_es = {
            "Front brake pads": "las pastillas de freno delanteras", "Rear brake pads": "las pastillas de freno traseras",
            "Front brake rotors": "los discos de freno delanteros", "Tire tread depth": "la banda de rodadura de las llantas",
            "Battery health": "la batería", "Cabin air filter": "el filtro de aire de cabina",
            "Engine air filter": "el filtro de aire del motor", "Wiper blades": "los limpiaparabrisas",
        }.get(c["label"], c["label"].lower())
        v, u, mn = c["value"], c["unit"], c["min_spec"]
        if c["verdict"] == "BELOW_MINIMUM":
            en_parts.append(f"Your {c['label'].lower()} measure {v}{u}, which is at or below the factory minimum of {mn}{u}. {why_en} Replacing them during today's visit is recommended for safety.")
            es_parts.append(f"{label_es.capitalize()} miden {v}{u}, en o por debajo del mínimo de fábrica de {mn}{u}. {why_es} Se recomienda reemplazarlas en la visita de hoy por seguridad.")
        elif c["verdict"] == "NEAR_LIMIT":
            en_parts.append(f"Your {c['label'].lower()} measure {v}{u}; the factory minimum is {mn}{u}, so they are close to the limit but not unsafe today. {why_en} Doing it now saves a second trip.")
            es_parts.append(f"{label_es.capitalize()} miden {v}{u}; el mínimo de fábrica es {mn}{u}, así que están cerca del límite pero no son inseguras hoy. {why_es} Hacerlo ahora evita un segundo viaje.")
        elif c["verdict"] == "OK":
            ok_en.append(c["label"].lower())
            ok_es.append(label_es)
        else:  # MISMATCH
            en_parts.append(f"A reading for your {c['label'].lower()} is being double-checked by your advisor before we share it.")
            es_parts.append(f"Su asesor está verificando una lectura de {label_es} antes de compartirla.")
    if ok_en:
        en_parts.append(f"Everything else checked ({', '.join(ok_en)}) is within the factory range.")
        es_parts.append(f"Todo lo demás revisado ({', '.join(ok_es)}) está dentro del rango de fábrica.")
    return severity, " ".join(en_parts), " ".join(es_parts)


def op_code_to_plain(op_code: str) -> str:
    table = {
        "R&R FRT PAD/RTR": "Replace front brake pads and rotors",
        "R&R RR PAD": "Replace rear brake pads",
        "4 TIRE REPL": "Replace four tires",
        "REPL BATT": "Replace battery",
        "REPL CABIN FLTR": "Replace cabin air filter",
        "REPL ENG AIR FLTR": "Replace engine air filter",
        "WIPER INSERTS": "Replace wiper blades",
        "LOF": "Oil and filter change",
        "MPI": "Multi-point inspection",
    }
    return table.get(op_code, op_code)
