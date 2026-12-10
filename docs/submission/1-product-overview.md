# Product Overview: KIRANA OS V2 — KIRA

**KIRANA OS** is a voice-first commerce operating system for Indian kirana (mom-and-pop) stores. It modernizes the traditional corner store with an AI assistant (KIRA) that understands English, Hindi, and Hinglish, connects to real MCP stdio servers, and manages product catalog, stock, pricing, customer memory, and supplier replenishment through a genuine tool-calling pipeline.

**Core experience:** A shopkeeper or customer speaks a natural-language order — "2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha" — and KIRA resolves products through MCP inventory lookup, checks live stock, offers in-category substitutes if needed, presents a quoted bill in Indian rupees, and upon confirmation atomically deducts stock and records the sale in SQLite. A product guide mode provides read-only explanations of the architecture and safeguards.

**Target user:** Kirana store owners and their customers who prefer voice interaction over typed interfaces or manual billing.

**Key capabilities:**
- Voice commerce via push-to-talk or text input in English, Hindi, Hinglish, and Kannada
- Real MCP tool execution: inventory search, stock checks, billing, customer history, supplier reorder drafting
- Customer memory: prior purchase resolution for phrases like "the biscuit I bought last time"
- Genuine autonomous replenishment: low-stock detection and supplier draft generation after each sale
- Transaction safety: idempotent confirmation tokens, price/stock re-validation, atomic stock deduction
- Multilingual: Saarvam Saaras STT and Bulbul TTS with auto language detection

**Verified technical claims (from repository):**
- Four independent FastMCP subprocesses (inventory, billing, customer, supplier) discovered through the official MCP Python client, with stdout carrying JSON-RPC
- SQLite WAL mode with integer paise-only pricing, stock thresholds, and target reorder levels
- Agent pipeline: Sarvam provider → typed intent adapter (agent__interpret_order) → Python business logic → MCP tool calls → SQLite
- 12-call turn limit per conversation; at most 8 items interpreted per turn
- Confirmation tokens bound to session:cart_version, re-validated on commit; idempotency key = session:cart_version
- Deterministic post-sale: low-stock check → supplier draft (deduplicated by product_id) → stock already deducted
- Read-only Product Guide mode using this file plus live runtime facts from mcp_logs

**Deployment and limits:**
- Frontend deployed publicly at https://kirana-ai-demo.vercel.app with SPA routing; it reports "Backend offline" until connected to a backend
- Backend stays local: one FastAPI worker on loopback; persistent SQLite and four stdio MCP subprocesses require a long-lived host, not serverless functions
- No authentication, payments, WhatsApp or external messaging
- Voice recognition and NL interpretation remain model-dependent and may request clarification