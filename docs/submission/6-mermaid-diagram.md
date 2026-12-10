# Mermaid Architecture Diagram

```mermaid
graph TD
    %% Frontend
    FW[Frontend (React/Vite/TS/Tailwind)]:::frontend
    FW -->|REST JSON| BE[FastAPI Backend:::backend]
    
    %% Backend core
    BE -->|lifespan + routes| AG[Agent (agent.py):::agent]
    BE -->|CORSRoutes| MCPH[MCP Hub (mcp_client.py):::mcp]
    BE -->|health| SARVAM[Sarvam AI Provider:::sarvam]
    
    %% MCP subprocesses
    MCPH -->|stdio JSON-RPC| INV[Inventory MCP:::mcp]
    MCPH -->|stdio JSON-RPC| BIL[Billing MCP:::mcp]
    MCPH -->|stdio JSON-RPC| CUS[Customer MCP:::mcp]
    MCPH -->|stdio JSON-RPC| SUP[Supplier MCP:::mcp]
    
    %% Database
    DB[(SQLite DB data/kirana.db)]:::db
    INV -->|SELECT/UPDATE| DB
    BIL -->|INSERT/UPDATE| DB
    CUS -->|SELECT| DB
    SUP -->|SELECT/INSERT| DB
    
    %% Sarvam flows
    SARVAM -->|STT (saaras:v4)| BE
    SARVAM -->|TTS (bulbul:v3)| BE
    
    %% Style classes
    classDef frontend fill:#E3F2FD,stroke:#1976D2,stroke-width:2px;
    classDef backend fill:#FFF3E0,stroke:#FB8C00,stroke-width:2px;
    classDef agent fill:#E8F5E9,stroke:#43A047,stroke-width:2px;
    classDef mcp fill:#F3E5F5,stroke:#8E24AA,stroke-width:2px;
    classDef db fill:#FFEBEE,stroke:#C62828,stroke-width:2px;
    classDef sarvam fill:#E1F5FE,stroke:#0277BD,stroke-width:2px;
```

**Diagram note:** The four MCP subprocesses (Inventory, Billing, Customer, Supplier) are independent stdio processes launched via `python -m backend.mcp_server <name>`. The MCP Hub manages a single owning task that enters/exits all four stdio contexts. All tool results flow through the Hub → SQLite `mcp_logs` table for observability.

```mermaid
%% Session flow — single order turn
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as Agent/Backend
    participant M as MCP Hub
    participant I as Inventory MCP
    participant B as Billing MCP
    participant C as Customer MCP
    participant S as Supplier MCP
    participant DB as SQLite
    
    U->>F: Voice or text order
    F->>A: /api/agent/chat
    A->>SARVAM: Sarvam complete() + agent__interpret_order
    SARVAM-->>A: One native tool call
    A->>A: Resolve products, check stock via MCP
    A->>M: call(inventory__check_stock, ...)
    M->>I: stdio call_tool
    I->>DB: SELECT stock FROM products
    I-->>M: {available:true/false}
    A->>M: call(billing__calculate_bill, ...)
    M->>B: stdio call_tool
    B-->>M: {items, total_paise}
    A->>F: /api/agent/response {bill, confirmation_token}
    F->>U: Display bill ₹66.00; Ask for confirmation
    U->>F: Confirm order
    F->>A: /api/agent/confirm
    A->>M: call(billing__commit_order, {session_id, cart_version, confirmation_token, idempotency_key})
    M->>B: stdio call_tool
    B->>A: Re-validates, BEGIN IMMEDIATE, deducts stock, writes order
    A->>M: call(inventory__get_low_stock, ...)
    M->>I: stdio call_tool
    I->>DB: SELECT * FROM products WHERE stock<=threshold
    I-->>M: {products:[{id,name,stock,threshold,target}]}
    A->>M: call(supplier__find_supplier, {product_id})
    M->>S: stdio call_tool
    S-->>M: {suppliers:[{id,name}]}
    A->>M: call(supplier__draft_reorder_message, {product_id, supplier_id})
    M->>S: stdio call_tool
    S-->>M: {draft_id, message}
    A->>F: Order complete; receipt shown
    F->>U: "Order #123 completed. Total ₹66. Stock updated."
```
