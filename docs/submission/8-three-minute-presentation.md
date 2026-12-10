# Three-Minute Presentation Script (Three Team Members)

## Timing: ~60 seconds per speaker + 30 seconds Q&A buffer

### Speaker 1 — Product & Problem (60s total: 20s intro + 40s problem/solution)

**(0:00–0:20) Opening**
**Speaker 1:** "Kirana stores are the backbone of Indian retail — 30 million+ independent grocery shops. But 90% still use paper billing, memory-based reordering, and have no real-time stock visibility. KIRANA OS changes that."

**(0:20–0:40) The problem**
**Speaker 1:** "Shopkeepers run out of stock without alerts. Reordering depends on informal memory. Billing software is English-only; most shopkeepers and customers speak Hindi or Hinglish. There's no integrated workflow from 'low stock' to 'supplier order.' And handwritten bills can have calculation errors or duplicate entries."

**(0:40–1:00) The solution — hand over to Speaker 2**
**Speaker 1:** "KIRANA OS is a voice-first commerce operating system. I'll now walk through the architecture — over to Speaker 2."

---

### Speaker 2 — Technical Architecture (60s total: 20s overview + 40s deep dive)

**(0:00–0:20) Architecture overview**
**Speaker 2:** "KIRANA OS has four independent layers. The React frontend at `/voice` handles voice I/O via Sarvam STT/TTS. FastAPI backend orchestrates the pipeline. Four FastMCP subprocesses — inventory, billing, customer, supplier — run as stdio processes discovered through the official MCP Python client. SQLite WAL database stores products, integer-paise pricing, stock, customers, orders, and MCP execution logs."

**(0:20–1:00) Deep dive — the agent pipeline**
**Speaker 2:** "The Agent in agent.py is the deterministic bridge. Sarvam Saaras STT turns audio into text, then the model returns exactly one native `agent__interpret_order` tool call. Python resolves products, checks stock via `inventory__check_stock`, resolves customer history, calls `billing__calculate_bill`, and presents a quoted bill. Critically: the model never sees prices, never checks stock, never commits a sale. All business logic is in Python services.py, called through genuine MCP tool execution. After confirmation, `billing__commit_order` atomically deducts stock under `BEGIN IMMEDIATE`, writes the receipt, and triggers deterministic low-stock + supplier draft generation."

**(1:00–1:30) Safety & verification**
**Speaker 2:** "Confirmation is bound to session:cart_version with a SHA-256 hash idempotency key. If the shopkeeper retries, the same sale is returned instead of double-deduction. Low-stock drafts are deduplicated by product_id. If post-sale drafting fails, the sale stands — the shopkeeper can retry confirmation safely. All 12 MCP calls per turn are logged to `mcp_logs` for observability."

**(1:30–1:45) Hand over**
**Speaker 2:** "That's the technical core. Speaker 3 will cover the Sarvam AI integration and the customer experience."

---

### Speaker 3 — Sarvam AI & Customer Experience & Submission (60s total: 20s Sarvam + 20s voice + 20s submission prep)

**(0:00–0:20) Sarvam AI integration**
**Speaker 3:** "Sarvam powers the entire voice pipeline. Saaras `saaras:v4` STT with auto-language detection handles English, Hindi, and Hinglish code-mixing — the natural language of Indian retail. Bulbul `bulbul:v3` TTS synthesizes short spoken replies as WAV with the `shubh` speaker. The provider enforces a single native tool call per turn (`agent__interpret_order`); the adapter schema is defined in intent.py and discovered through MCP. Provider usage is recorded in the session and persisted to SQLite. Text mode remains fully available if microphone, STT, TTS, or network fails."

**(0:20–0:40) Voice commerce flow**
**Speaker 3:** "A shopkeeper says '2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha.' KIRA transcribes via Sarvam STT, resolves products through MCP inventory search, checks live stock, offers substitutes if unavailable, quotes ₹66.00, and on confirmation atomically deducts stock and records the sale. The same flow works in Hindi: 'दो किलो चीनी और एक टाटा नमक का बिल बनाओ' — verified in our live_demo.py test script. Kannada support is also built into the intent adapter."

**(0:40–1:00) Hackathon submission**
**Speaker 3:** "Our submission includes: product overview, problem statement, technical architecture with Mermaid diagram, 90-second demo script, three-minute presentation, 20 probable judge questions with answers, hackathon submission description, and final verification checklist. All technical claims are based on the actual repository — we have not modified application source code, dependencies, or deployment configuration."

**(1:00–1:15) Closing**
**Speaker 3:** "KIRANA OS brings intelligent operations to small stores — without replacing the shopkeeper. Voice, multilingual, genuine MCP execution, transaction safety, and autonomous replenishment. Thank you."

---

### Q&A Buffer (30s)
**Moderator:** "Any questions? We have 30 seconds for quick questions before the open session."

(If pressed: the team should be ready to discuss the 12-call turn limit, the idempotency key design, or the deterministic post-sale replenishment.)