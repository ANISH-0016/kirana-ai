# Hackathon Submission Description

## Product Name: KIRANA OS

**Tagline:** Voice-first commerce operating system for Indian kirana stores.

**Problem:** 30+ million independent grocery stores in India rely on paper billing, memory-based reordering, and have no real-time stock visibility. Language barriers (Hinglish/Hindi/English), no autonomous replenishment, and transaction errors from handwritten bills are daily pain points.

**Solution:** KIRANA OS replaces paper with KIRA, a voice-first AI assistant that understands English, Hindi, and Hinglish. KIRA resolves products through four genuine MCP stdio servers (inventory, billing, customer, supplier), checks live SQLite stock, presents quoted bills in Indian rupees, and upon confirmation atomically deducts stock and records the sale. After each sale, the system automatically detects low stock and deduplicates supplier reorder drafts.

**Technical highlights (all from the actual repository):**
- Four independent FastMCP subprocesses discovered and called through the official MCP Python client — no simulated tool outputs.
- SQLite WAL database with integer-paise-only pricing, stock thresholds, target reorder levels, and MCP execution logs.
- Agent pipeline: Sarvam Saaras STT → typed intent adapter (`agent__interpret_order`) → Python business logic → MCP tool calls → SQLite. The model never makes business decisions; all IDs, prices, and stock checks come from MCP/SQLite.
- Confirmation safety: token bound to `session:cart_version`, idempotency key prevents double-deduction, `BEGIN IMMEDIATE` atomic writes.
- Deterministic post-sale: low-stock check → supplier draft (deduplicated by product_id) → sale not rolled back if drafting fails.
- Multilingual: Sarvam Saaras STT auto-detects English/Hindi/Hinglish/Kannada; Bulbul TTS synthesizes replies.
- Read-only Product Guide mode using verified knowledge + live runtime facts from MCP logs.

**Deployment:** Public frontend at https://kirana-ai-demo.vercel.app (KIRA LIVE at `/voice`). The backend runs as a single local FastAPI worker on 127.0.0.1:8000 with four stdio MCP subprocesses; it is not hosted because serverless functions cannot preserve SQLite or long-lived MCP processes. The deployed site honestly shows "Backend offline" until pointed at a reachable backend. No authentication, payments, or external messaging. Both services run on localhost during judging.

**Nine docs included in this submission:**
1. Product overview
2. Problem statement and solution
3. Technical architecture
4. Sarvam AI integration explanation
5. MCP server architecture and tool descriptions
6. Mermaid architecture diagram
7. 90-second demonstration script
8. Three-minute presentation script for three team members
9. Twenty probable judge questions with concise answers
10. Hackathon submission description (this file)
11. Final verification checklist (next file)

**Judge takeaway:** KIRANA OS proves that voice-first commerce for Indian kirana is practical, multilingual, transaction-safe, and built on genuine MCP-to-SQLite integration — not model hallucination. It gives small store owners intelligent operations without replacing their role.