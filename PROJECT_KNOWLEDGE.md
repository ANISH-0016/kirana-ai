# KIRANA OS — verified product knowledge

KIRANA OS is a browser voice-commerce assistant for small Indian grocery stores. The public-facing experience is KIRA LIVE at `/voice`; the existing merchant console at `/merchant` shows sales, inventory, customers, supplier drafts and MCP observability. All seed people, products and orders are synthetic. No WhatsApp, payments or external supplier messages.

## Voice pipeline
- Browser `MediaRecorder` captures push-to-talk audio. Web Audio API resamples it to mono 16-bit 16 kHz WAV in the browser.
- Sarvam Saaras (`saaras:v4`, auto language detection, `transcribe` mode) turns the WAV into text. English, Hindi, Hinglish and Kannada are supported by the provider.
- The existing typed-intent agent receives the transcript. Sarvam `sarvam-105b` returns exactly one native `agent__interpret_order` tool call; Python makes every business decision.
- Sarvam Bulbul (`bulbul:v3`, speaker `shubh`) synthesizes short spoken replies as WAV. Text mode remains available when microphone, STT, TTS or network fails.

## Commerce architecture
- Four independent FastMCP stdio servers: inventory, billing, customer and supplier. The backend starts real subprocesses, discovers 17 tools and calls them through the official MCP Python client. Tool output is never simulated.
- SQLite stores products, integer-paise prices, stock, customers, orders, order items, stock movements, sessions, MCP logs and supplier drafts.
- The intent adapter may resolve catalog and history through MCP. Prices, stock availability, substitutes and totals come from SQLite through MCP, never from the model.
- If a requested product has insufficient stock, KIRA offers real in-category alternatives and waits for explicit approval. Rejection or ambiguity keeps inventory unchanged.

## Safety and billing
- Before confirmation the cart is quoted by `billing__calculate_bill`. Stock is not deducted.
- Confirmation is bound to the session, cart version, exact quoted prices and an expiring random token. The token is shown only to the trusted UI, never to the model and never in MCP logs.
- `billing__commit_order` revalidates prices and stock inside SQLite `BEGIN IMMEDIATE`, deducts stock once and writes the receipt atomically.
- The idempotency key is `session:cart_version`; duplicate or concurrent confirmations return the same sale instead of deducting twice.
- Changed prices, changed stock, stale tokens, expired tokens, unresolved substitutions and injected SQL failures abort the whole transaction.
- After a successful sale the backend deterministically checks low stock and creates deduplicated supplier reorder drafts. A drafting failure does not roll back the completed sale; confirmation can be retried safely.

## Customer memory
- A session is scoped to one selected customer. Purchase history is read through `customer__get_purchase_history`.
- Phrases such as “the biscuit I bought last time” are resolved against that customer's actual completed orders, then checked against live stock. History never overrides the selected customer.

## Product Guide mode
- Guide mode is read-only. It has no tools, cannot confirm orders or change stock, and uses this file plus live runtime facts.
- Runtime facts include MCP server status, discovered tool names, real call counts and average latency by server, and the last completed receipt with its recorded execution rows.
- KIRA must state limitations truthfully. The persistent SQLite plus stdio-MCP backend requires a long-lived process and writable disk; ordinary serverless functions are not compatible.

## Known limitations
- One local backend worker on loopback by default; no authentication or multi-user accounts.
- Voice recognition and natural-language interpretation remain model-dependent and can request clarification.
- The static frontend is deployed at https://kirana-ai-demo.vercel.app, but no public backend is hosted. Without a reachable backend the site reports "Backend offline" and cannot execute MCP tools.
- At most eight requested items are interpreted per turn and at most twelve conversational MCP calls are allowed.
- History lookup considers the five most recent completed orders.
