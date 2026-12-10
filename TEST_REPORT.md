# Verification — 10 December 2026

## Automated integration tests

`./scripts/python.ps1 -m pytest -q`: **12 passed** in 33.78s. One upstream Starlette/httpx deprecation warning; no failures.

These tests explicitly mock only Sarvam model responses. SQLite transactions and all MCP processes, initialization, discovery and executions are real.

- Four servers initialize and discover 17 tools.
- Seed counts: 40 products, 8 customers, 25 historical orders, 5 suppliers; repeated seeding does not duplicate records.
- ₹66 demo: historical Good Day, unavailable stock, explicit Parle-G approval, unchanged inventory before confirmation, exact final quantities 4/14/24.
- Duplicate and concurrent confirmations create one sale and deduct once.
- Database prices, positive integer quantities, nonnegative inventory and stock-adjustment idempotency enforced.
- Changed prices, changed stock, stale tokens and expired confirmation rejected.
- Injected mid-transaction failure rolls back order, items, stock and movements.
- Cancellation and substitute rejection preserve inventory; ambiguous biscuit requests need clarification.
- Absolute quantity edits preserve other cart items and invalidate previous confirmation.
- Customer context cannot be overridden by model tool calls.
- Real MCP logs cover all four servers, have measured latency, and exclude raw confirmation tokens.
- Low-stock reorder drafts persist and deduplicate.
- REST routes, incremental events, quote refresh, repeated confirmation and application restart persistence pass.
- Voice audio validation enforces non-empty WAV, 1–30 second duration and a 2 MB limit.

## Live Sarvam checks

`scripts/test_sarvam.py`: **passed** using the official Sarvam SDK `chat.completions_v2`, `sarvam-105b`, `reasoning_effort="none"`.

- Minimal completion returned "Namaste."
- Native `inventory__search_products` tool call executed through the official MCP stdio client.

`scripts/test_voice.py`: **passed** for `en-IN`, `hi-IN` and `kn-IN` using the installed SDK (`saaras:v4`, `bulbul:v3`, speaker `shubh`). Each language completed real STT → completion → TTS.

`scripts/test_voice_pipeline.py`: **passed**. Bulbul synthesized *"भैया, दो मैगी, एक दूध और पिछली बार वाला बिस्किट।"*; Saaras returned *"भैया, 2 मैगी, 1 दूध और पिछली बार वाला बिस्किट।"*; the agent called real MCP tools and reached `AWAITING_SUBSTITUTION` for Good Day; approving Parle-G produced the exact ₹66.00 quote; stock remained 6/15/25 before confirmation. TTS payload: 171,872 bytes.

Final `scripts/live_demo.py` run: **passed**, using an isolated temporary database and actual model responses.

- Official Hinglish demo: ₹66, Maggi 6→4, milk 15→14, Parle-G 25→24; one completed sale even after a repeated confirmation; 44-unit Maggi reorder draft; all four MCP servers used.
- Unfamiliar English order: three turmeric packs plus two toor dal packs = ₹405; cancellation preserved stock.
- Hindi order: two sugar packs plus one Tata Salt = ₹118, with a Hindi-script reply.
- Hindi modification: sugar changed to three, salt retained, new total ₹163.

Live language interpretation remains model-dependent; invalid or ambiguous results fail recoverably rather than fabricate success.

## Frontend, browser and voice UI

- `npm run build`: **passed** (TypeScript and Vite). Latest build: 1,595 modules; JavaScript 310.32 kB / 98.67 kB gzip; CSS 43.47 kB / 10.13 kB gzip.
- Windows blocked native Rollup; the official WASM package builds successfully without disabling system protections.
- Browser test on the local dev server: the official order was submitted through the real UI, Good Day triggered a genuine substitution, Parle-G approval produced a ₹66.00 bill, confirmation created receipt #28, and the MCP timeline showed real executions from all four servers.
- Guide mode answered with recorded facts only: four connected servers, 17 discovered tools, per-server recorded call counts and mean latencies, and receipt #28 for Rahul at 6,600 paise with 12 execution rows.
- Voice states were exercised for Ready, Understanding, Executing tools, Speaking, Awaiting confirmation, Complete and Error. `Space` push-to-talk, tap-to-send, mute, stop, retry, text fallback and "New order" are wired to real recorder/audio/session objects.
- The automated browser run used the text composer and synthesized audio; physical microphone hardware was not available to the agent. MediaRecorder permission, device-busy, insecure-context and empty-audio paths have explicit user-facing errors.
- Source credential scan: passed. `SARVAM_API_KEY` exists only in ignored `.env`; no credential is present in frontend source or the built bundle.

## Deployment

- Public GitHub repository: https://github.com/ANISH-0016/kirana-ai
- Vercel production: https://kirana-ai-demo.vercel.app
- Verified unauthenticated: `/voice`, `/merchant` and `/` each return HTTP 200 and serve the SPA shell. The deployed KIRA LIVE page renders the full interface and reports "Backend offline" because no backend is connected.
- Backend deployment is **not** available: persistent SQLite and four long-lived FastMCP stdio subprocesses are incompatible with Vercel serverless functions, and no approved long-lived host was provisioned. The deployed site must not be represented as executing MCP tools or persisting sales.

## Scope

Local single-worker backend with a public static frontend. No authentication, payments, external supplier messages, WhatsApp or multi-user support. Live-demo databases are isolated; the running store database persists separately. Actual usage and latency are recorded, never synthesized.
