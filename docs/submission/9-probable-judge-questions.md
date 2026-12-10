# Twenty Probable Judge Questions with Concise Answers

1. **Q: "This voice commerce system relies on Sarvam AI. What happens if the API key is missing or the service is down?"**
   **A:** "The backend gracefully degrades: text input still works through the REST API, and TTS fallback shows replies as on-screen text. The health endpoint (`/api/health`) exposes `sarvam_configured`; the UI shows 'Backend online · voice key missing' when the key is absent. All non-voice functionality operates without Sarvam."

2. **Q: "How many MCP tool calls happen per user turn, and what limits exist?"**
   **A:** "The agent enforces a 12-conversational-MCP-call limit per turn, and the intent adapter resolves at most 8 items per turn. In a typical order (3–4 products), 3–5 MCP calls occur: search_stock, check_stock, calculate_bill, and optionally commit_order + get_low_stock + find_supplier + draft_reorder_message after confirmation."

3. **Q: "Can the model modify stock prices or invent products?"**
   **A:** "No. The model returns only one `agent__interpret_order` call per turn. All product IDs, prices, and stock checks are resolved by Python through MCP → SQLite. The model never sees pricing data and never executes business logic. All data comes from the seeded product catalog or customer order history."

4. **Q: "What if a customer wants 10 units of a product that only has 5 in stock?"**
   **A:** "The agent calls `inventory__check_stock` first. If stock is insufficient, it offers in-category alternatives via `inventory__find_alternatives`. The customer can approve a substitute or reject and revise the order. No items are committed beyond available stock — the `BEGIN IMMEDIATE` guard in `adjust_stock` prevents oversale."

5. **Q: "How does customer memory work for new vs. returning customers?"**
   **A:** "Each session is scoped to one selected customer. For returning customers, phrases like 'the biscuit I bought last time' trigger `customer__get_purchase_history` against that customer's five most recent completed orders. The matched product ID is then checked against live stock. New/ walk-in customers have no history; the system asks for product names explicitly."

6. **Q: "What prevents double-deduction if the shopkeeper confirms the order twice?"**
   **A:** "The idempotency key is `session:cart_version`. In `commit_order`, the database checks: if an order already exists with that idempotency_key, it returns the existing order_id instead of inserting a new row and re-deducting stock. This is verified in the live_demo.py assertions — running confirm twice still yields exactly one extra order in the DB."

7. **Q: "Does the system work offline or only with internet?"**
   **A:** "The frontend can run locally with the backend on localhost. Sarvam STT/TTS requires internet (API calls). However, text input mode works entirely offline once the backend is running, because all business logic is in the FastAPI + SQLite process. The voice pipeline needs Sarvam for STT/TTS; the text composer works without it."

8. **Q: "How does substitution approval work in practice?"**
   **A:** "When `check_stock` returns an unavailable product, the agent calls `find_alternatives` for in-category matches. The frontend shows a substitution box with available alternatives (name, price, stock). The shopkeeper clicks 'approve' (which calls `/agent/substitute` with the selected product_id) or 'reject' (which clears the substitution and lets the customer revise the whole cart). Inventory is unchanged until a new bill is prepared."

9. **Q: "What database schema ensures data integrity?"**
   **A:** "SQLite with WAL mode, foreign keys enabled, and `busy_timeout=10000`. Key constraints: `CHECK(price_paise>=0)`, `CHECK(stock>=0)`, `CHECK(threshold>=0)`, `CHECK(target>=threshold)`, `UNIQUE(idempotency_key)` on orders, `UNIQUE(pending_drafts)` on reorder_drafts(product_id) WHERE status='PENDING'. `BEGIN IMMEDIATE` in `commit_order` and `adjust_stock` ensures serializable writes."

10. **Q: "Can the system handle multiple customers in the same store?"**
    **A:** "Each session selects one customer from the dropdown (8 seeded: Rahul, Priya, Amit, Neha, Suresh, Vikram, Anita, or walk-in). The agent pipeline uses the selected `customer_id` for history resolution. Multiple concurrent sessions are possible but not authenticated — this is a single-local-worker deployment. The merchant console at `/merchant` shows all orders and customers for the logged-in store."

11. **Q: "What Sarvam models are used, and are they configurable?"**
    **A:** "STT: `saaras:v4` with `mode='transcribe'` and auto-language detection. TTS: `bulbul:v3` with speaker `shubh`, `speech_sample_rate=22050`, `output_audio_codec='wav'`. Model names are read from `.env` as `SARVAM_STT_MODEL` and `SARVAM_TTS_MODEL`. The provider call in voice.py has a 60-second timeout with retry logic for 429 rate errors."

12. **Q: "How does the system handle the 'out of stock' scenario where there are no alternatives?"**
    **A:** "If `find_alternatives` returns empty, the agent state becomes `AWAITING_CLARIFICATION`. The frontend prompts: 'Please clarify: include the full order when you reply.' The customer can remove the unavailable item, choose a different product, or start a new order. Stock is unchanged — no deduction occurs until confirmation."

13. **Q: "What observability does the system provide?"**
    **A:** "Every MCP tool call is logged to `mcp_logs` with session_id, server, tool, arguments (redacted), result (redacted), status (success/error), latency_ms, and timestamp. The frontend observes this via `/mcp/status` (server connectivity + tool count) and `/mcp/logs` (recent executions). The product guide mode shows real runtime facts: total calls, success rates, average latency, and the last completed receipt with its execution records."

14. **Q: "Can the shopkeeper edit the bill after seeing it but before confirming?"**
    **A:** "Yes. The 'Refresh bill' button calls `/agent/sessions/{sid}/quote`, which re-runs `prepare()` with the current pending_cart. This issues a new confirmation token and clears the old one. Prices and stock are re-validated. The shopkeeper can also remove or change items before confirming."

15. **Q: "What happens if the shopkeeper's internet connection drops mid-order?"**
    **A:** "If the backend is running locally on loopback, the SQLite database remains accessible as long as the process is alive. If the frontend loses connectivity to the backend, the session state is preserved in SQLite. The shopkeeper can refresh the page and resume. If Sarvam TTS fails during spoken reply, the text reply is shown instead (the UI falls back to text)."

16. **Q: "Is the system limited to the seeded 42 products, or can the shopkeeper add new products?"**
    **A:** "The seeded catalog of 42 products spans 12 categories and is the only inventory in this deployment. There is no admin UI to add new products in the current V1. New products would require a database migration or direct SQLite edit. The system is designed for a single local backend worker; multi-tenant product management is not part of this hackathon scope."

17. **Q: "How does the reorder draft deduplication work?"**
    **A:** "The `reorder_drafts` table has a unique index: `UNIQUE INDEX pending_drafts ON reorder_drafts(product_id) WHERE status='PENDING'`. When `draft_reorder_message` runs after a sale, it uses `INSERT ... ON CONFLICT(product_id) WHERE status='PENDING' DO UPDATE SET quantity=excluded.quantity,message=excluded.message'. This means: if a pending draft already exists for that product, it updates the quantity and message; if not, it creates a new draft. After a draft is sent/confirmed its status changes from 'PENDING' and it won't be duplicated."

18. **Q: "Can the system handle Hinglish code-mixing like '2 packet Maggi chahiye'?"**
    **A:** "Yes. Sarvam Saaras STT auto-detects Hindi+Hinglish mixing. The intent adapter `agent__interpret_order` accepts queries in English, Hindi, or Hinglish. The product search in services.py uses `instr(lower(name),lower(?))` and product_aliases table which includes Hinglish aliases (e.g., 'maggi,noodles,मैगी'). The system resolves 'Maggi' regardless of language script. The agent's system prompt explicitly says: 'Understand English, Hindi and Hinglish.'"

19. **Q: "What's the '90-second demo' scenario, and can it be reproduced?"**
    **A:** "The demo: select customer Rahul, send '2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha.' Expected: agent resolves Maggi (2), milk (1), Parle-G biscuit (1, from history); stock check passes; bill ₹66.00; on confirm: stock becomes Maggi 4, milk 14, Parle-G 24; order # inserted; supplier draft for Maggi (44 units). This is verified by `scripts/live_demo.py` which asserts all these conditions and passes. The same flow works in Hindi: 'दो किलो चीनी और एक टाटा नमक का बिल बनाओ' — also tested in live_demo.py."

20. **Q: "Why should judges choose KIRANA OS over other retail AI demos?"**
    **A:** "Because it's not a mock or a frontend-only demo. Every price check, stock validation, bill calculation, and order commit is a genuine MCP tool call through stdio to real FastMCP subprocesses, with results persisted in SQLite. The voice pipeline uses Sarvam AI but the business logic is entirely deterministic Python. It addresses real kirana pain points: multilingual voice, customer memory, low-stock auto-drafting, and transaction-safe confirmation — all in one system that can run on a single laptop in a kirana store."