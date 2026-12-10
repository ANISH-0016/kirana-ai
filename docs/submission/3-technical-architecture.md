# Technical Architecture

## High-Level Diagram (Mermaid — included in section 6)

```
graph TD
    FW[Frontend (React/Vite)] -->|REST API| BE[FastAPI Backend]
    BE -->|stdio JSON-RPC| MCP[Four FastMCP Subprocesses]
    MCP -->|SQLite queries| DB[(SQLite DB<br/>data/kirana.db)]
    SARVAM[Sarvam AI] -->|STT/TTS| BE
    BE -->|Sarvam provider| SARVAM
```

## Components

### 1. Frontend (React + Vite + TypeScript + Tailwind)
- Seven routes: `/voice`, `/merchant`, `/agent`, `/inventory`, `/orders`, `/customers`, `/suppliers`, `/observatory`
- Voice component: `MediaRecorder` → WAV → `/api/voice/transcribe` → Sarvam STT
- `/api/voice/synthesize` → Sarvam Bulbul TTS → audio playback
- `/api/agent/*` REST endpoints for session management, chat, confirm, cancel, substitute, refresh quote
- MCP activity pane polls `/mcp/logs` and `/mcp/status` for real execution records
- Read-only product guide mode uses this file + live runtime facts

### 2. FastAPI Backend (`backend/app.py`)
- Lifespan: seeds database, starts MCPHub, creates Agent with SarvamProvider
- CORS: `http://localhost:5173,http://127.0.0.1:5173`
- Routes: `/api/agent/sessions`, `/api/agent/chat`, `/api/agent/sessions/{sid}/quote`, `/api/agent/confirm`, `/api/agent/cancel`, `/api/agent/substitute`, `/api/agent/events/{sid}`, `/api/products`, `/api/inventory/low-stock`, `/api/orders`, `/api/orders/{oid}/receipt`, `/api/customers`, `/api/customers/{cid}/history`, `/api/suppliers`, `/api/suppliers/reorder-drafts`, `/api/mcp/logs`, `/api/mcp/status`, `/api/health`
- Health endpoint reveals whether `SARVAM_API_KEY` is configured
- Voice router (`/api/voice/transcribe`, `/api/voice/synthesize`, `/api/voice/turn`) with rate-limited Sarvam calls

### 3. Agent (`backend/agent.py`)
- Wraps SarvamProvider; enforces 12-MCP-call turn limit; at most 8 items per turn
- `create()` — new session; `chat()` — main pipeline entry
- Pipeline: system prompt + USER transcript → Sarvam `complete()` → must return exactly one `agent__interpret_order` tool call → `Intent` model validated → Python resolves products, history, stock, substitutes, billing
- `prepare()` — normalizes cart, calls `inventory__check_stock`, if unavailable offers alternatives, calls `billing__calculate_bill`, sets `AWAITING_CONFIRMATION` with token
- `confirm()` — calls `billing__commit_order` with `idempotency_key = session:cart_version`; then deterministic low-stock + supplier draft
- `substitute()` — replaces unavailable product with approved alternative; re-prepares bill
- `cancel()` — validates version, sets state=CANCELLED, inventory unchanged

### 4. MCP Hub (`backend/mcp_client.py`)
- Single owning task (async) that enters/exits stdio contexts for four servers
- Servers: `inventory`, `billing`, `customer`, `supplier`
- For each server name in `TOOLS dict`, launches `sys.executable -m backend.mcp_server <name>` via stdio
- Discovers tools on startup; stores schemas `name__tool_name` for later calls
- Queue-based job execution: `call(name, args, session_id)` → puts job on queue → waits on future
- `_execute(name, args, session_id)` → splits `name__tool`, calls `session.call_tool(tool, args)` with 30s timeout
- Logs every call to `mcp_logs` table: session_id, server, tool, arguments, result, status, latency_ms
- Status tracking: `self.status[name] = {'status': 'connected'|'offline'|'unavailable', 'tools': N}`

### 5. MCP Servers (`backend/mcp_server.py`)
- Four independent FastMCP processes, one per category
- CLI: `python -m backend.mcp_server <name>` → `FastMCP('kirana-<name>')`
- For each tool in `TOOLS[name]`, registers `getattr(services, tool)` with name and description
- Transport: stdio only; stdout reserved for JSON-RPC
- No shared state; each server is a isolated subprocess

### 6. Services (`backend/services.py`)
- All business logic: `normalize()`, `search_products()`, `check_stock()`, `find_alternatives()`, `get_product_details()`, `get_low_stock()`, `adjust_stock()`, `quote_on()`, `calculate_bill()`, `commit_order()`, `get_receipt()`, `get_recent_orders()`, `find_customer()`, `get_purchase_history()`, `get_frequent_products()`, `get_customer_preferences()`, `find_supplier()`, `draft_reorder_message()`, `get_reorder_drafts()`
- Integer paise only; `CHECK: stock + delta >= 0` guard in `adjust_stock()`
- Idempotent `adjust_stock()` via `idempotency_key` conflict detection
- `commit_order()`: re-validates confirmation hash, cart version, prices, stock; atomically deducts stock; writes order_items + stock_movements; sets session state=COMPLETED; returns receipt

### 7. SQLite Database (`backend/db.py`)
- WAL mode; foreign keys enabled; `busy_timeout=10000`
- Tables: products, product_aliases, customers, orders, order_items, suppliers, supplier_products, reorder_drafts, stock_movements, agent_sessions, mcp_logs
- Seed data: 42 products across categories (Noodles, Dairy, Biscuits, Essentials, Flour, Rice, Pulses, Oil, Tea, Coffee, Laundry, Cleaning, Personal care, Snacks, Bakery, Spreads, Spices, Drinks), 8 customers, 5 suppliers, seeded orders with historical purchase data
- `agent_sessions`: `pending_cart`, `unresolved_items`, `pending_substitution`, `approved_quote`, `confirmation_hash`, `confirmation_expires`, `state` (IDLE|RESOLVING_ORDER|AWAITING_SUBSTITUTION|AWAITING_CLARIFICATION|AWAITING_CONFIRMATION|COMMITTING|COMPLETED|CANCELLED), `language` default English
- `mcp_logs`: every tool call from every session is recorded for observability

### 8. Sarvam AI Integration (`backend/provider.py` — not shown but imported)
- SarvamSaaras STT: auto-language detection, `saaras:v4` model, `mode='transcribe'`
- Sarvam Bulbul TTS: `bulbul:v3`, speaker `shubh`, `output_audio_codec='wav'`, `speech_sample_rate=22050`
- One native tool call per turn: `agent__interpret_order`; model never makes business decisions
- Provider usage recorded in `s['usage']` and persisted to `agent_sessions.usage`

## Data Flow — Order Example

1. User speaks: "2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha"
2. Frontend → `/api/voice/transcribe` → Sarvam STT → Hindi/Hinglish text
3. `/api/agent/chat` → Agent.chat() → Sarvam `complete()` with system prompt + USER transcript + `TOOL={agent__interpret_order}` → model returns exactly one `agent__interpret_order` call
4. Python resolves `intend.action='add'`, `intent.items=[RequestedItem(query='Maggi', quantity=2), RequestedItem(query='doodh', quantity=1), RequestedItem(query='biscuit', quantity=1, previous_purchase=true)]`
5. Python calls `inventory__search_products(query='Maggi')` → product ID 1; `inventory__search_products(query='doodh')` → product ID 2; `customer__get_purchase_history(customer_id, limit=5)` → resolves "biscuit" to product ID 4 (Parle-G, previously bought by customer)
6. Python calls `inventory__check_stock(items=[{product_id:1,qty:2},{product_id:2,qty:1},{product_id:4,qty:1}])` → Maggi available (6→after quote), milk available (15), Parle-G available (25)
7. Python calls `billing__calculate_bill(items=...)` → quote `{items: [{...}], total_paise: 6600}`
8. Agent sets state=`AWAITING_CONFIRMATION`, `confirmation_hash=sha256(token)`, `confirmation_expires=time.time()+900`, saves session
9. Frontend shows bill ₹66.00; shopkeeper confirms → `/api/agent/confirm` with `cart_version` and `confirmation_token`
10. `/api/agent/confirm` → `billing__commit_order(session_id,cart_version,confirmation_token,idempotency_key=session:cart_version)` → re-validates hash, prices, stock → `BEGIN IMMEDIATE` → deducts stock: Maggi 6→4, milk 15→14, Parle-G 25→24 → inserts order + order_items + stock_movements → session state=COMPLETED → returns receipt
11. Deterministic post-sale: `inventory__get_low_stock()` → Maggi stock 4<=threshold 5 → reorder qty 1; supplier draft `44` units for product 1 (but wait, seed data shows target 48, stock 4 → reorder 44). Draft deduplicated by product_id. Sale not rolled back if drafting fails.

## Concurrency & Safety

- SQLite `BEGIN IMMEDIATE` in `commit_order()` and `adjust_stock()` ensures serializable writes
- Idempotency key `session:cart_version` prevents double-deduction on retry
- Stock guard `stock+delta >= 0` prevents negative inventory
- Low-stock drafts deduplicated by `UNIQUE INDEX pending_drafts ON reorder_drafts(product_id) WHERE status='PENDING'`
- MCP call timeout 30s; errors surfaced as ValueError; no partial commits

## Verified vs Pending

| Feature | Status |
|---|---|
| Four FastMCP subprocesses (inventory, billing, customer, supplier) | Verified — launched via stdio, tools discovered on startup |
| SQLite WAL mode with integer paise pricing | Verified — schema in db.py seed |
| MCP tool execution through official Python client | Verified — `_execute` calls `session.call_tool` |
| Agent 12-call turn limit + 8-item max | Verified — agent.py lines 84-87, 118 |
| Confirmation token bound to session:cart_version | Verified — agent.py lines 176-196 |
| Atomic stock deduction under `BEGIN IMMEDIATE` | Verified — services.py lines 53-64 |
| Deterministic post-sale low-stock + supplier draft | Verified — agent.py lines 181-189, services.py lines 132-145 |
| Read-only Product Guide mode | Verified — `voice.guide_context()` + PROJECT_KNOWLEDGE.md; no tools execute |
| Public frontend on Vercel with SPA routing | Verified — https://kirana-ai-demo.vercel.app, HTTP 200 on `/voice`, `/merchant`, `/` |
| Hosted Python backend | Not available — persistent SQLite + four stdio MCP subprocesses need a long-lived host |
| Payments, WhatsApp, external messaging | Not present |
| Multi-user / authentication | Not present |