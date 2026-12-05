# ServicePulse

Proactive service status companion for Tekion ARC / DSE.
Tek-Qubit Women of Impact 2026, Theme 3 (Customer Experience). Team TekGirls: Jigyasa, Hardee, Safiya.

When you drop your car at a dealership you usually get one "checked in" text and then nothing until it's ready, so people call the service desk. ServicePulse listens to the repair-order events the dealership system already produces and turns them into updates a customer can actually use: a live timeline, an early warning when the pickup time is slipping, and inspection findings explained in plain words with the price taken straight from the DMS. Advisors don't type anything extra.

This is our Stage 3 prototype. It runs a full visit end to end with three screens that update live.

## Running it

You need Python 3.10+ and Node 18+. Nothing else (no Redis, no DB server, no API keys), and it works without internet.

```bash
./start.sh
```

First run installs dependencies, then it starts the backend on :8000 and the frontend on :5173 and opens the browser. Ctrl+C stops both.

| | URL |
|---|---|
| Home | http://localhost:5173 |
| Dealer simulator (plays the role of ARC / DMS) | http://localhost:5173/dealer |
| Advisor console | http://localhost:5173/advisor |
| Customer view (what the SMS link opens) | http://localhost:5173/c/rav4-maria |
| API docs | http://127.0.0.1:8000/docs |

If you'd rather run the two halves yourself:

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000 --reload

cd frontend
npm install && npm run dev
```

There's also a script that pushes one complete visit through the API and asserts on each step:

```bash
cd backend && .venv/bin/python test_flow.py
```

## Demo walkthrough

We present with three windows open: dealer on the left, advisor in the middle, and the customer page in a narrow window on the right so it looks like a phone. Nothing needs refreshing.

1. **Check-in.** On the dealer page press *Run scripted visit*. The phone timeline moves Check-in → Bay → Inspection. The dealer page shows 6 raw DMS events but only 3 debounced away: technician clock-in/out and bay reassignments never reach the customer.
2. **Technician note.** The MPI panel has the transcript of the tech's voice note. As you edit it (or dictate with the mic button in Chrome), the chips below update: *front pads 2 mm NEAR LIMIT, rotors 26.8 mm OK*. That's the spec matcher pulling measurements out of the text and checking them against the Toyota table.
3. **Advisor gate.** The estimate is $796, above our $500 auto-send limit, so it lands in the advisor queue. The advisor sees the raw note on the left, the text the customer will read on the right (editable), and the DMS price lock with its hash. Press *Approve & send*.
4. **Customer decision card.** The phone gets the card: *Checked against OEM specs · Advisor reviewed*, the wear gauge, the itemised DMS estimate. Tap *Is this urgent for safety today?*: answered from the spec data. Tap *Can I get a discount?*: handed to the advisor, shows up in the inbox with RO context. Reply from the advisor and it appears in the customer chat.
5. **Approve.** Tap *Approve repair*. The rotor isn't in stock, so a parts hold starts, the ETD flips to DELAY RISK, and a heads-up alert arrives with *Works for me / Request shuttle*. Shuttle requests show in the advisor inbox.
6. **Busy shop.** Drag bays to 12 and free techs to 0, press *+60m*. The window moves and the existing alert is updated in place instead of sending another text. *Why* on the phone lists the reasons in plain English.
7. **Wi-Fi drops.** Press *Simulate outage*, then fire *Parts arrived*. The phone shows "last confirmed update 9:12" rather than guessing. Reconnect and the queued event replays.
8. **Done.** Fire *Repair complete*, *QC pass*, *Vehicle ready*. The phone shows the ready card with a Tekion Pay button.
9. **Audit.** The advisor page has every action with a timestamp: who sent what, the quote ID and hash on the customer's approval, the debounced and queued events, the handoffs.
10. **Spanish.** Tap *ES* on the phone. Everything switches, including the generated explanation and alerts.

Other presets worth showing: *Transcription error* (pads at 24 mm, which is more than a brand-new pad) gets blocked and the advisor is asked to re-measure. *Small item* (a $70 cabin filter) goes straight to the customer with no advisor step.

*Reset* on the dealer page puts everything back.


## What's in here

```
backend/app/
  main.py          FastAPI routes + the /ws websocket
  engine.py        event handling, debounce, stages, alerts, guardrails, audit
  etd_model.py     delay-risk model (sklearn GradientBoosting + shop rules)
  spec_matcher.py  transcript -> measurements -> OEM spec check -> EN/ES text
  dms.py           mock price book, parts stock, quote hashing
  qa.py            customer Q&A and advisor handoff
  data/oem_specs.json
backend/test_flow.py
frontend/src/
  views/           CustomerView, DealerView, AdvisorView
  lib/             api client, websocket store, types
  components/ui.tsx
```

How the pieces map to what we proposed:

- **Event stream and state machine.** 16 raw event types collapse into 7 customer stages. Bay/tech churn within 90 s is grouped. If the DMS link is down, events queue and replay on reconnect.
- **Spec-checked MPI summaries.** Regex extraction of component + value + unit from the transcript; verdicts BELOW_MINIMUM / NEAR_LIMIT / OK / MISMATCH against a per-model table (min, replace-soon, factory-new). Readings above factory-new are treated as transcription errors and block auto-send. The explainer is template based and never mentions money.
- **DMS price lock.** Quote lines are copied from the price book and SHA-256 hashed. The hash is re-checked when the customer taps approve.
- **ETD alerts.** Shop rules give the reasons; a GradientBoosting classifier + regressor (trained on 6,000 synthetic RO rows, 96% holdout accuracy) gives the probability and slip. We blend them 50/50. Open delay alerts are refreshed rather than duplicated.
- **Advisor guardrails.** Holds for safety-critical findings, estimates over $500, spec mismatches, or notes with no measurable values. Advisor can edit the customer text before release.
- **Q&A with handoff.** Timing, status, safety and glossary questions are answered from RO data and each answer shows what it was grounded on. Price, scope, warranty and complaints go to the advisor.
- **Consent and quiet hours** are checked when an alert is created; the alert says if it was queued or only shown on the page.
- **Audit log** in SQLite, filterable per RO.

What's simulated: the ARC/DMS event source (buttons instead of webhooks), SMS delivery (we show the web page it would link to), the technician video (placeholder), and the training data for the delay model. We deliberately didn't put an LLM in the path: the template explainer is deterministic, works offline, and the guardrails around it are the point. Swapping the template for a model call is a change inside `spec_matcher.explain`.

## Questions we expect

**Why rules and ML, not just ML?** An advisor has to be able to say why the pickup window moved. Rules give that; the model sharpens the number as real history accumulates. Both are visible on the dealer page.

**Can the explanation get a price wrong?** It can't see prices. They come from the DMS, get hashed, and the hash is verified on approval.

**What if speech-to-text hears 24 instead of 2?** The spec table knows a new pad is 11 mm. Anything above that is a mismatch, auto-send stops, and the advisor is told to re-measure.

**How would it connect to ARC?** The gateway is one endpoint (`POST /api/dealer/ros/{id}/events`) taking the same event types ARC emits. The simulator buttons just call it.

**Won't customers get spammed?** Debounce on raw events, in-place updates to an open delay alert, and consent + quiet-hour checks at delivery.
