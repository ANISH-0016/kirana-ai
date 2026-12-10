# Problem Statement and Solution

## Problem

Indian kirana stores (30+ million independent grocery shops) still rely on manual paper-based billing, memory-based reordering, and limited inventory tracking. Key pain points:

- **No real-time stock visibility**: Shopkeepers run out of popular items (Maggi, milk, salt) without alerts until customers complain.
- **Memory-dependent reordering**: Regulars' prior purchases are remembered informally; new customers have no history.
- **Language barriers**: Most billing software is English-only; shopkeepers and customers often speak Hindi, local dialects, or Hinglish.
- **No autonomous replenishment**: When stock is low, the shopkeeper must manually call a supplier or visit a wholesaler — no integrated workflow.
- **Transaction errors**: Handwritten bills can have calculation errors, price mismatches, or duplicate entries; no idempotent confirmation.

## Solution — KIRANA OS

KIRANA OS replaces paper billing with a voice-first AI assistant (KIRA) that:

1. **Understands the language of the store**: Sarvam Saaras STT auto-detects English, Hindi, Hinglish, and Kannada. The system accepts code-mixed Hinglish (e.g., "2 Maggi, ek doodh").
2. **Checks real stock via MCP**: Before any quote, `inventory__check_stock` queries SQLite live. If Maggi has 6 units and the order asks for 2, it passes; if stock < requested, the agent offers in-category substitutes.
3. **Resolves customer memory**: Phrases like "woh wala biscuit jo pichli baar liya tha" trigger `customer__get_purchase_history` for the selected customer, then match the previously purchased product ID against live stock.
4. **Quotes and commits atomically**: `billing__calculate_bill` proposes a total; `billing__commit_order` re-validates prices and stock inside `BEGIN IMMEDIATE`, deducts stock once, and writes the receipt. The idempotency key `session:cart_version` prevents double-deduction on retry.
5. **Autonomous replenishment**: After each completed sale, the backend checks `inventory__get_low_stock`, then for each under-threshold product calls `supplier__find_supplier` and `supplier__draft_reorder_message` — deduplicated by product_id. The sale is not rolled back if drafting fails; the shopkeeper can retry confirmation.
6. **Multimodal**: Voice (push-to-talk or text) + browser dashboard (merchant console at `/merchant`) for inventory, orders, customers, suppliers, and MCP observability.

**Why voice-first is useful for Indian kirana customers:**
- Many shopkeepers are more comfortable speaking than typing; a conversational interface matches how they already negotiate with customers.
- Hinglish code-mixing ("2 Maggi, ek doodh") is the natural language of Indian retail; the system handles it without requiring English typing.
- Voice keeps the shopkeeper's hands free for handling stock, attending walk-in customers, and managing the counter.
- A single interaction replaces multiple steps: search → price check → stock check → bill → confirm → receipt.

**Verified features (from repository):**
- Four real MCP servers (inventory, billing, customer, supplier) with discovered tools, not simulated.
- SQLite stores products, integer paise prices, stock, thresholds, targets, customers, orders, and reorder drafts.
- Customer history resolution against the five most recent completed orders per customer.
- Low-stock detection: `stock <= threshold` → `target - stock` = reorder quantity.
- Supplier drafts are deduplicated by product_id; one pending draft per product.

**Pending features:**
- Public deployment not verified; the backend is a single local worker on loopback.
- No payments integration, no WhatsApp supplier messaging, no multi-user accounts.
- Model-dependent clarification may be needed for ambiguous orders.