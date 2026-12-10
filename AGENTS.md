# KIRANA OS

- Backend: FastAPI, sqlite3/WAL, `backend/services.py` transactional business rules. Integer paise only.
- Four independent FastMCP stdio processes in `backend/mcp_server.py`; the owning task in `mcp_client.py` initializes, discovers, calls and closes official SDK sessions. Stdout is protocol only.
- Sarvam native typed intent tool extracts language intent; Python dispatches catalog/history/stock/billing/supplier operations exclusively through MCP. No fake responses or model fallback. One model completion per turn, at most 12 conversational MCP calls; deterministic post-sale restocking is separate.
- `agent.py` persists carts, states and versioned confirmation. Never expose commit/stock adjustment to the model. Confirmation tokens stay out of model input and logs.
- Frontend: React/Vite/TypeScript/Tailwind/Lucide, seven routes. Read-only screens use REST; workflow writes go through MCP. Events poll incrementally.
- Commands: `python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`; `python -m pytest -q`; `python scripts/test_sarvam.py`; `python scripts/live_demo.py`; `cd frontend && npm run build`.
- On this Windows host, use `./scripts/python.ps1` in place of `python`; it uses the existing interpreter plus local venv packages. Rollup uses its official WASM package because native modules are blocked here.
- Single local backend worker, loopback only; no authentication, payments, external messaging or deployment. Never commit `.env`, data databases, dependencies or credentials. Preserve existing credentials.
- Tests explicitly mock only model responses; MCP processes and SQLite are real. Live scripts require credentials and never print them. `live_demo.py` isolates its database.
