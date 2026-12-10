# Release Ready — KIRA V2.1

Date: 10 December 2026
Scope: market catalogue, shared cart, Sarvam voice, merchant console, backend connectivity, MCP execution.

## Implementation status

| Area | Status | Notes |
|---|---|---|
| Visual grocery catalogue (`/market`) | Complete | Real products/stock from `/api/products`, search, category and stock filters, frequent/essential rails, responsive grid. |
| Product images | Complete (vector) | First-party CSS/SVG pack art per category with icon fallbacks; no external image URLs, so no broken links. Not photographs. |
| Shared cart | Complete | `/api/cart/update` quotes through MCP; same session (`sessionStorage`) is used by `/market` and `/voice`; stock changes only after trusted confirmation. |
| Sarvam voice assistant | Complete | Push-to-talk, Saaras STT, Bulbul TTS, barge-in, stop, mute, text fallback, compact 3-line reply with expandable full text; structured `ui_action` for catalogue/cart/low-stock/alternatives. |
| Backend connectivity | Complete | Central API client with timeout/network/JSON errors; health status + retry; CORS defaults include 5173/5174 and demo origins; health reports MCP counts. |
| Genuine MCP execution | Complete | Four real stdio FastMCP servers; voice/cart dispatch only through MCP; no model fallback or fake data. |
| Merchant inventory | Complete | Grid/table toggle, search, category/stock filters, audited stock adjustment via protected loopback/merchant-key endpoint. |
| Responsive UI | Complete | Mobile/desktop layouts for market, voice, inventory and shell. |

The previously reported `lucide-react` error (`TS2305: no exported member 'Tea'`) is fixed by using the supported `Coffee` icon and updated references.

## Actual test results

- Frontend production build: **passed** — `tsc -b && vite build`, 1,598 modules, 341.51 kB JS (107.62 kB gzip), 65.45 kB CSS.
- Backend regression suite: **12 passed**, 1 warning (Starlette `httpx` deprecation), ~34 s.
- Complete ordering workflow (real MCP + SQLite, model mocked): **passed** — substitution approval, ₹66 quote, trusted confirm, stock `6/15/25 → 4/14/24`, duplicate confirm idempotent, supplier draft 44 units, customer history, all four MCP servers logged, token absent from logs.
- Live endpoints: health `ok`, 4/4 MCP; dashboard 25 orders / ₹1,995; 40 products; shared-cart quote ₹55; out-of-stock Good Day returned 2 real alternatives via `check_stock` + `find_alternatives`.
- Browser runtime: `/market` 52 cards (40 catalogue + rails), `/inventory` 40 cards + 40 adjust controls, `/merchant` “Backend online · 4/4 MCP”; zero console errors.
- Stock adjustment: +1/−1 verified, net zero, audited movement rows recorded.

## Production build status

**Passing.** `frontend/dist` is current; no TypeScript errors.

## Known limitations

- Product visuals are local generated vector art, not photographs or licensed product imagery.
- Frontend deployment is static; the FastAPI/SQLite/MCP backend is local-only and must run separately on port 8000.
- No authentication; stock adjustments are loopback-only unless `MERCHANT_API_KEY` is set.
- One local backend worker; SQLite + stdio MCP are not serverless-compatible.
- Physical microphone hardware/permission could not be tested by the agent; STT/TTS were verified through the API pipeline.
- No payments, WhatsApp or external supplier messaging.

## Remaining blockers

- No approved long-lived Python host for the backend, so the hosted frontend shows “Backend offline” until a backend is reachable.
- Agent 02 owns release engineering: commit, push and deployment were intentionally not performed.

RELEASE_READY
