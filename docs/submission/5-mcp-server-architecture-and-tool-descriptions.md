# MCP Server Architecture and Tool Descriptions

## Overview
KIRANA OS uses four independent FastMCP subprocesses, each running as a stdio-linked Python process. The MCP Hub (`backend/mcp_client.py`) manages their lifecycle, discovers their tools on startup, and routes tool calls through a queue. No RPC over network stdio: each server is a separate `python -m backend.mcp_server <name>` process, and all JSON-RPC travels through its stdout/stderr.

## Server Launch

The MCP Hub starts four servers in `_run()` (mcp_client.py lines 34-48):

```python
for name in TOOLS:  # names: inventory, billing, customer, supplier
    env={k:v for k,v in os.environ.items() if 'SARVAM' not in k and 'API_KEY' not in k}
    env['KIRANA_DB']=str(DB_PATH)
    env['PYTHONUNBUFFERED']='1'
    params=StdioServerParameters(command=sys.executable,args=['-m','backend.mcp_server',name],cwd=str(ROOT),env=env)
    read,write=await stack.enter_async_context(stdio_client(params))
    session=await stack.enter_async_context(ClientSession(read,write))
    await session.initialize()
    discovered=await session.list_tools()
    self.sessions[name]=session
    for tool in discovered.tools:
        self.schemas[f'{name}__{tool.name}']={...}
    self.status[name]={'status':'connected','tools':len(discovered.tools)}
```

- `TOOLS` dict is defined in `mcp_server.py` line 6-11, mapping category names to services.py function names.
- Each server launches: `sys.executable -m backend.mcp_server <name>` where `<name>` is one of `inventory`, `billing`, `customer`, `supplier`.
- The `name` argument is passed as `sys.argv[1]` in `mcp_server.py` line 14.
- Environment: `KIRANA_DB` set to the SQLite path; `SARVAM_API_KEY` and other AI keys deliberately excluded.
- All four servers run within a single `AsyncExitStack`; they are shut down together when `hub.close()` is called (mcp_client.py line 64-66).

## Tool Registry (from mcp_server.py)

| Category | Functions (from services.py) |
|---|---|
| **inventory** | `search_products`, `check_stock`, `find_alternatives`, `get_product_details`, `get_low_stock`, `adjust_stock` |
| **billing** | `calculate_bill`, `commit_order`, `get_receipt`, `get_recent_orders` |
| **customer** | `find_customer`, `get_purchase_history`, `get_frequent_products`, `get_customer_preferences` |
| **supplier** | `find_supplier`, `draft_reorder_message`, `get_reorder_drafts` |

Each function is registered with `server.add_tool(getattr(services,tool), name=tool, description=tool.replace('_',' '))` (mcp_server.py line 17). The `description` is the function name with underscores replaced by spaces. The `inputSchema` is derived from the Pydantic `BaseModel` defined in services.py (e.g., `Item` model for functions taking a list of items).

## Tool Call Flow (from mcp_client.py)

### 1. Discovery (startup)
When the Hub starts, it calls `session.list_tools()` on each stdio session. The discovered tool names and inputSchemas are stored in `self.schemas[f'{name}__{tool.name}']`. This happens once at startup; tools are never re-discovered during runtime.

### 2. Scheduling a call
Any backend code calls `await hub.call(name, args, session_id)` (mcp_client.py line 68-72). This enqueues a job: `(name, args, session_id, future)`. The Hub's worker loop picks it up and executes `_execute()`.

### 3. Execution (`_execute`)
```python
async def _execute(self,name,args,session_id):
    server,tool=name.split('__',1)       # e.g. 'inventory__check_stock'
    start=time.perf_counter()
    status='success'
    result={}
    try:
        response=await asyncio.wait_for(self.sessions[server].call_tool(tool,args),30)
        if response.isError:
            detail=' '.join(c.text for c in response.content if c.type=='text')
            raise ValueError(detail[:500])
        result=response.structuredContent
        if result is None:
            result=json.loads(next(c.text for c in response.content if c.type=='text'))
        self.status[server]['status']='connected'
        return result
    except Exception as e:
        status='error'
        if not isinstance(e,ValueError): self.status[server]['status']='unavailable'
        result={'error':str(e)[:500] if isinstance(e,ValueError) else 'MCP transport failure'}
        raise ValueError(result['error']) from None
    finally:
        with db() as c:
            c.execute('INSERT INTO mcp_logs(session_id,server,tool,arguments,result,status,latency_ms) VALUES(?,?,?,?,?,?,?)',
                      (session_id,server,tool,json.dumps(sanitize(args),ensure_ascii=False),
                       json.dumps(sanitize(result),ensure_ascii=False),status,round((time.perf_counter()-start)*1000,2)))
```
Key points:
- Name is split into `server` + `tool` on `__` (e.g. `inventory__check_stock` → server=`inventory`, tool=`check_stock`).
- 30-second wall-clock timeout via `asyncio.wait_for`.
- If the tool returns an error response, the detail text is extracted and raised as `ValueError` — no provider credentials are exposed (mcp_client.py line 83-84).
- If `structuredContent` is None, the result is parsed from the first text content block (common MCP pattern).
- Latency is measured in ms and inserted into `mcp_logs` alongside session_id, server, tool, sanitized arguments, and sanitized result.
- `sanitize()` (mcp_client.py lines 12-16) redacts values containing substrings like `token`, `secret`, `key`, `contact`, `preferences`, `customer_name` from arguments and results before logging. This is why payloads in the observability pane are redacted.

### 4. Status tracking
After a successful call, `self.status[server]['status']='connected'` (line 88). If the exception is not a `ValueError`, the status becomes `'unavailable'` (line 92). This status is exposed to the frontend at `/api/mcp/status` and displayed as color-coded chips in the UI.

## Verified Tool Details

### Inventory tools (6 functions)
| Tool | Parameters (from services.py Pydantic) | What it does |
|---|---|---|
| `search_products(query)` | `query: str` (min 1, max 100) | Fuzzy search product name/alias; returns product dicts with id, name, category, price_paise, stock |
| `check_stock(items: [Item])` | `Item.product_id: int gt 0`, `Item.quantity: int gt 0 le 1000` | Returns each item with `available: stock >= requested` boolean |
| `find_alternatives(product_id, quantity)` | `product_id: int`, `quantity: int gt 0` | Returns up to 5 in-category products with `stock >= quantity` |
| `get_product_details(product_id)` | `product_id: int gt 0` | Returns full product row: id, name, category, price_paise, stock, threshold, target |
| `get_low_stock()` | none | Returns products where `stock <= threshold`: `*{..., reorder_quantity: target-stock}` |
| `adjust_stock(product_id, delta, reason, idempotency_key)` | all required; `delta: int`, `reason: str`, `idempotency_key: str` | `BEGIN IMMEDIATE` SQLite transaction; idempotency key conflict detected; guard `stock+delta >= 0` |

### Billing tools (4 functions)
| Tool | Parameters | What it does |
|---|---|---|
| `calculate_bill(items: [Item])` | same `Item` model | Calls `quote_on()` internally → returns `{items: [{name, price_paise, total_paise}], total_paise}` |
| `commit_order(session_id, cart_version, confirmation_token, idempotency_key)` | all strings; `idempotency_key` expected as `f'{session_id}:{cart_version}'` | Re-validates hash, cart version, prices, stock under `BEGIN IMMEDIATE`; deducts stock; writes order + items + movements; returns receipt dict |
| `get_receipt(order_id)` | `order_id: int` | Returns order dict + customer name + order items with `quantity * price_paise = total_paise` |
| `get_recent_orders(limit)` | `limit: int 1..50` | Returns orders with customer name; newest first |

### Customer tools (4 functions)
| Tool | Parameters | What it does |
|---|---|---|
| `find_customer(query)` | `query: str` | `instr(lower(name),lower(?))>0` → up to 8 matching customers `{id, name}` |
| `get_purchase_history(customer_id, limit)` | `customer_id: int`, `limit: int 1..5` | Returns last N completed orders; each order has its items (via `get_receipt`) |
| `get_frequent_products(customer_id)` | `customer_id: int` | Returns top 5 products by lifetime purchase quantity for that customer |
| `get_customer_preferences(customer_id)` | `customer_id: int` | Returns `json.loads(preferences)` from customers table; default `{'note':'Synthetic demo customer'}` |

### Supplier tools (3 functions)
| Tool | Parameters | What it does |
|---|---|---|
| `find_supplier(product_id)` | `product_id: int` | Returns `{suppliers: [{id, name}, ...]}` who carry that product via `supplier_products` join |
| `draft_reorder_message(product_id, supplier_id)` | both `int gt 0` | If product stock `<= threshold` and supplier carries it, creates a `reorder_drafts` row with message `"Namaste, please supply {quantity} units of {p['name']}. Please confirm availability and delivery. — KIRANA OS"`; returns the draft dict |
| `get_reorder_drafts()` | none | Returns all drafts with supplier name + product name, ordered by draft id desc |

## Observability: MCP Logs

Every tool call is written to the `mcp_logs` table (db.py line 53):
```sql
CREATE TABLE IF NOT EXISTS mcp_logs(
  id INTEGER PRIMARY KEY,
  session_id TEXT,
  server TEXT NOT NULL,
  tool TEXT NOT NULL,
  arguments TEXT NOT NULL,
  result TEXT NOT NULL,
  status TEXT NOT NULL,
  latency_ms REAL NOT NULL,
  timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
)
```

- `arguments`: sanitized JSON of the input dict (keys with `token`, `secret`, `key`, `contact`, `preferences`, `customer_name` redacted to `[redacted]`)
- `result`: sanitized JSON of the output dict
- `status`: `success` or `error`
- `latency_ms`: measured with `time.perf_counter()` from call start to result receipt
- `server`: the category name (`inventory`, `billing`, `customer`, `supplier`)

The frontend observes this data at:
- `/api/mcp/status` → `{'servers': {name: {'status': 'connected'|'offline'|'unavailable', 'tools': N}}}`
- `/api/mcp/logs` → recent logs (used by the activity panel in voice.tsx)

## Concurrency

- Only one owning task (the Hub's `_run()` coroutine) interacts with all four stdio clients. This avoids multiple async tasks competing for the same stdio processes.
- The queue is `asyncio.Queue()`; jobs are picked FIFO. Each job waits on a `future` object so the caller `await future` gets the result exactly once.
- If a server crashes (exception not `ValueError`), its status becomes `'unavailable'` and subsequent calls raise `ValueError('MCP transport failure')`. The owning task does NOT restart the server — it's designed for a single local worker where restart would be a manual operation.

## Verified vs Pending

| Aspect | Status |
|---|---|
| Four independent FastMCP subprocesses launched via stdio | Verified — `mcp_server.py` line 18: `server.run(transport='stdio')` |
| Tools discovered via `session.list_tools()` on startup | Verified — `mcp_client.py` lines 42-48 |
| All 17 tool functions mapped from `services.py` | Verified — `mcp_server.py` TOOLS dict lists all functions |
| Tool arguments sanitized before logging to SQLite | Verified — `mcp_client.py` `sanitize()` + `mcp_logs` table |
| 30-second timeout per tool call | Verified — `mcp_client.py` `_execute()` line 80 |
| Status tracking: connected/offline/unavailable | Verified — `mcp_client.py` `self.status` dict, exposed at `/api/mcp/status` |
| Single owning task; no concurrent stdio access | Verified — `mcp_client.py` `_run()` has one `AsyncExitStack` |
| No server auto-restart if they crash | Verified — if they crash, status becomes `'unavailable'`; manual restart required |
| Public deployment not verified for multi-process stdio | Pending — this is a single-local-worker setup; the stdio protocol is verified but long-running process management is not tested in deployment |