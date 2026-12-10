# KIRANA OS V2 — KIRA

Small Stores. Intelligent Operations.

KIRA is a multilingual voice-commerce assistant for Indian kirana stores. Speak or type an order in English, Hindi, Hinglish or Kannada. KIRA resolves real products, checks live stock, offers genuine substitutes, quotes a bill and commits the sale only after explicit confirmation. Four independent FastMCP stdio servers and SQLite perform every catalog, billing, history and supplier operation.

The merchant dashboard from V1 is preserved: `/merchant`, `/agent`, `/inventory`, `/orders`, `/customers`, `/suppliers` and `/observatory` are unchanged in behaviour. `/` and `/voice` open the KIRA LIVE voice experience.

## Start

Python 3.11+ and Node 20.19+ (or 22.12+) are required. From this directory:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
# Copy .env.example to .env only if .env does not already exist.
# Set SARVAM_API_KEY locally; never put it in frontend code.
./scripts/python.ps1 -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173/voice for KIRA LIVE or http://127.0.0.1:5173/merchant for the dashboard. API docs are at http://127.0.0.1:8000/docs. Dependencies are already installed in this workspace. On this Windows host, `scripts/python.ps1` uses the existing interpreter plus local venv packages. On other hosts, activate the venv and use `python` normally.

If a Windows policy blocks venv Python during installation, install into its local package directory with an allowed base interpreter:

```powershell
uv pip install --python <allowed-python.exe> --target .venv/Lib/site-packages -r requirements.txt
```

The frontend uses the official Rollup WebAssembly package because native DLLs are blocked on this host. No system protection needs disabling.

## Voice experience

- **Push-to-talk**: tap the orb or hold `Space`; tap again or release to send. Recordings are capped at 25 seconds, converted to 16 kHz mono WAV in the browser, and sent to Sarvam Saaras.
- **Real visual states**: Ready, Listening, Transcribing, Understanding, Executing tools, Speaking, Awaiting confirmation, Awaiting substitute, Clarification needed, Complete, Cancelled and Error. The orb and waveform react to the live microphone or Bulbul playback level, never to a fabricated animation.
- **Genuine progress**: the MCP timeline reads real incremental execution logs. The UI switches to "Executing tools" only when new tool rows arrive.
- **Barge-in and fallback**: tapping the orb or mute stops playback. Every reply is also rendered as text, and the composer keeps working when the microphone or TTS is unavailable.
- **Read-only Product Guide**: switch to Product guide and ask how the system works. It explains verified architecture, live tool counts/latencies and the last completed order from real records. It cannot change stock or confirm orders. Guide mode executes no MCP tools.
- **Safe confirmation**: the model never receives confirmation tokens. The order panel is the only place a sale can be confirmed, and a stale bill must be refreshed before committing.

Supported display/voice languages: English, Hindi, Hinglish and Kannada. Sarvam language detection is automatic for STT; replies use a selected Bulbul voice (`shubh`, `ritu` or `priya`).

## Demo

Open `/voice`, select **Rahul**, then tap the orb and say:

> Bhaiya, 2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha.

Good Day from Rahul's history is out of stock, so KIRA asks for a real in-category substitute. Choose **Parle-G**. Review the ₹66.00 bill and click **Confirm order**. Stock becomes Maggi 4, milk 14, Parle-G 24. A receipt and supplier draft appear. No supplier message is sent.

Typing the same order into the composer exercises the identical backend path. To reset the demo database, stop the backend first, then run:

```powershell
./scripts/python.ps1 -m backend.db --reset-demo
```

Seeding is idempotent and persists at `data/kirana.db`.

## Checks

```powershell
./scripts/python.ps1 -m pytest -q
./scripts/python.ps1 scripts/test_sarvam.py
./scripts/python.ps1 scripts/test_voice.py
./scripts/python.ps1 scripts/test_voice_pipeline.py
./scripts/python.ps1 scripts/live_demo.py
cd frontend
npm run build
```

- `pytest`: 12 integration tests. Only model responses are mocked; MCP subprocesses, discovery, executions and SQLite are real.
- `test_sarvam.py`: live completion plus a native provider tool call through MCP.
- `test_voice.py`: real Saaras STT → Sarvam completion → Bulbul TTS round-trips for English, Hindi and Kannada.
- `test_voice_pipeline.py`: Bulbul speech → Saaras transcript → agent → real MCP → ₹66 quote, with unchanged stock before confirmation.
- `live_demo.py`: isolated-database official demo, unfamiliar order and Hindi modification using real model responses.

See `TEST_REPORT.md` for measured results.

## Architecture and limits

Sarvam makes one bounded native tool call per turn to a typed intent adapter. The adapter resolves products and customer history through discovered MCP tools. Python then deterministically checks stock, applies explicit substitute approval and calculates the bill. IDs, prices and stock decisions never come from model-generated text.

Confirmation is bound to a session, cart version and exact database quote, expires after 15 minutes, and commits atomically under SQLite `BEGIN IMMEDIATE`. Idempotent retries cannot deduct stock twice. Refreshing a saved bill issues a new token. Post-sale low-stock checks and supplier drafts are deterministic, deduplicated and separate from the conversational call budget.

Run a single backend worker on loopback. There is no authentication, payment, WhatsApp, external messaging or multi-user support. Customer context is fixed per session. Unresolved products require clarification; at most eight item requests are interpreted per turn. History lookup uses the five most recent completed orders. Read-only dashboard routes query SQLite directly; workflow writes go through MCP. MCP activity uses incremental polling, not simulated events.

## Deployment status

Verified on 10 December 2026:

- **Source**: https://github.com/ANISH-0016/kirana-ai (branch `main`, release commit `4684fba`)
- **Frontend (Vercel, production)**: https://kirana-ai-demo.vercel.app — returns HTTP 200; `VITE_API_BASE_URL` is baked into the production bundle at build time.
  - **KIRA LIVE**: https://kirana-ai-demo.vercel.app/voice
  - **Merchant console**: https://kirana-ai-demo.vercel.app/merchant
- **Backend**: not yet deployed. Render free tier (configured in `render.yaml`) is the intended host; it requires one-time dashboard setup. Until the backend URL exists, the deployed frontend honestly reports "Backend offline".

SPA rewrites route every non-API path to `index.html`. The build uses `VITE_API_BASE_URL` as the backend origin; when unset it calls the same origin.

A persistent SQLite database plus four long-lived FastMCP stdio subprocesses cannot run on Vercel serverless functions. Render free web services run the real FastAPI process with genuine MCP subprocesses, **but their disk is ephemeral: `data/kirana.db` is recreated and reseeded on every redeploy, restart or free-instance sleep, so demo data may reset.** No paid infrastructure is used.

To deploy the backend: create a Render free Blueprint service from this repository (`render.yaml` is picked up automatically), then set `SARVAM_API_KEY` in the Render environment. CORS already allows this Vercel origin (`https://kirana-ai-demo.vercel.app`). If the service is created under a different name, update `VITE_API_BASE_URL` and redeploy the frontend:

```powershell
# after the backend URL is known
vercel env rm VITE_API_BASE_URL production
"https://your-render-service.onrender.com" | vercel env add VITE_API_BASE_URL production
vercel --prod   # run from the repository root
```

For local judging, run both commands in Start and use http://127.0.0.1:5173/voice. Do not claim that the Vercel deployment persists SQLite data or executes MCP tools remotely.

Sarvam reference: https://docs.sarvam.ai/api/token-factory/models
