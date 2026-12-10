# 90-Second Demonstration Script

## Setup (10s)
- Backend: `./scripts/python.ps1 -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`
- Frontend: `cd frontend` → `npm run dev` → http://127.0.0.1:5173/voice
- Select customer **Rahul**. Confirm the header says **Backend online** and all four servers are connected.

## Step 1 — Speak the order (25s)
Hold `Space` or tap the orb and say:

> "Bhaiya, 2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha."

- The orb shows **Listening**, then **Transcribing** while Sarvam Saaras returns text.
- KIRA shows **Understanding**, then **Executing tools** only when real MCP rows appear in the timeline.
- Rahul's history resolves "woh wala biscuit" to Good Day, but Good Day is out of stock.
- The order panel asks for a real substitute instead of guessing.

## Step 2 — Approve the substitute (15s)
- Point at the substitution panel: Parle-G, its real price and live stock.
- Click **Parle-G**.
- The bill recalculates to **₹66.00**: 2 × Maggi ₹28 + milk ₹28 + Parle-G ₹10.
- Stock is untouched; the state reads **Awaiting confirmation**.

## Step 3 — Confirm the sale (20s)
- Say "Confirm order" or click **Confirm order · ₹66.00**.
- `billing__commit_order` re-validates the token, cart version, prices and stock, then commits under `BEGIN IMMEDIATE`.
- Stock becomes Maggi 4, milk 14, Parle-G 24. Receipt #XX and a 44-unit Maggi supplier draft appear.
- Bulbul speaks the verified completion reply; the state reads **Order complete**.

## Step 4 — Product Guide is read-only (15s)
- Switch to **Product guide** and ask: "Explain the MCP architecture and the last completed transaction."
- KIRA reports four connected servers, 17 discovered tools, real recorded call counts/latencies and the receipt just created.
- Point out that guide mode executes no tools and cannot confirm orders.

## Step 5 — Honest deployment boundary (5s)
- Open https://kirana-ai-demo.vercel.app/voice.
- The public frontend renders the full experience and truthfully shows **Backend offline**.
- Explain that persistent SQLite and four stdio MCP subprocesses need a long-lived Python host, so the backend stays local for judging.

**Total time: ~90 seconds.**

## Key points to say out loud
1. **Real voice loop**: Saaras STT → one typed Sarvam completion → Python orchestration → real MCP → Bulbul TTS.
2. **No fabricated tools**: every price, stock check, substitute and commit is an actual stdio MCP execution.
3. **Customer memory**: "woh wala biscuit" resolves from recorded purchase history.
4. **Transaction safety**: token + cart version + idempotency key prevent duplicate deduction.
5. **Autonomous replenishment**: low-stock detection and deduplicated supplier draft follow the sale.
6. **Read-only guide**: runtime facts come from recorded logs and receipts, never invented numbers.
