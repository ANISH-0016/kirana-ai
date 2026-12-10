import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .db import seed, rows
from . import services
from .agent import Agent, session
from .mcp_client import MCPHub

@asynccontextmanager
async def lifespan(app):
    seed()
    hub=MCPHub()
    await hub.start()
    app.state.hub=hub
    app.state.agent=Agent(hub)
    try: yield
    finally: await hub.close()

app=FastAPI(title='KIRANA OS',lifespan=lifespan)
_default_origins='http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,https://kirana-ai-demo.vercel.app,https://kirana-os-demo.vercel.app'
app.add_middleware(CORSMiddleware,allow_origins=[o.strip() for o in os.getenv('CORS_ORIGINS',_default_origins).split(',') if o.strip()],allow_methods=['GET','POST','OPTIONS'],allow_headers=['Content-Type'])

@app.exception_handler(ValueError)
async def bad_request(request:Request,exc:ValueError):
    return JSONResponse(status_code=400,content={'error':str(exc)})

class NewSession(BaseModel):
    customer_id:int|None=None
class Chat(BaseModel):
    session_id:str
    message:str=Field(min_length=1,max_length=2000)
class Version(BaseModel):
    session_id:str
    cart_version:int=Field(ge=0)
class Confirm(Version):
    confirmation_token:str=Field(min_length=20,max_length=200)
class Substitute(Version):
    product_id:int|None=None
class CartItem(BaseModel):
    product_id:int=Field(gt=0)
    quantity:int=Field(ge=0,le=1000)
class CartEdit(BaseModel):
    session_id:str
    items:list[CartItem]=Field(max_length=40)
class StockChange(BaseModel):
    delta:int=Field(ge=-100000,le=100000)
    reason:str=Field(min_length=1,max_length=200)
    idempotency_key:str=Field(min_length=1,max_length=100)

def merchant_guard(request:Request):
    """Stock writes are merchant-console only: never an MCP tool or model action."""
    key=os.getenv('MERCHANT_API_KEY','').strip()
    if key:
        if request.headers.get('X-Merchant-Key','')!=key:
            raise ValueError('Merchant API key required for stock changes')
        return
    host=request.client.host if request.client else ''
    if host not in ('127.0.0.1','::1','localhost','testclient'):
        raise ValueError('Stock changes are local-only unless MERCHANT_API_KEY is set')

@app.post('/api/agent/sessions')
async def create(body:NewSession): return app.state.agent.create(body.customer_id)
@app.post('/api/agent/chat')
async def chat(body:Chat): return await app.state.agent.chat(body.session_id,body.message)
@app.get('/api/agent/sessions/{sid}')
async def get_session(sid:str): return app.state.agent.response(session(sid))
@app.post('/api/agent/sessions/{sid}/quote')
async def refresh_quote(sid:str): return await app.state.agent.refresh_quote(sid)
@app.post('/api/agent/confirm')
async def confirm(body:Confirm): return await app.state.agent.confirm(body.session_id,body.cart_version,body.confirmation_token)
@app.post('/api/agent/cancel')
async def cancel(body:Version): return await app.state.agent.cancel(body.session_id,body.cart_version)
@app.post('/api/agent/substitute')
async def substitute(body:Substitute): return await app.state.agent.substitute(body.session_id,body.cart_version,body.product_id)
@app.post('/api/cart/update')
async def update_cart(body:CartEdit): return await app.state.agent.set_cart(body.session_id,[i.model_dump() for i in body.items])
@app.get('/api/agent/events/{sid}')
async def events(sid:str,after:int=0): return {'events':rows('SELECT * FROM mcp_logs WHERE session_id=? AND id>? ORDER BY id LIMIT 200',(sid,after))}
@app.get('/api/products')
async def products(q:str='',category:str=''):
    return {'products':rows("SELECT * FROM products WHERE instr(lower(name),lower(?))>0 AND (?='' OR category=?) ORDER BY name",(q,category,category))}
@app.post('/api/inventory/{product_id}/stock')
async def change_stock(product_id:int,body:StockChange,request:Request):
    merchant_guard(request)
    return services.adjust_stock(product_id,body.delta,body.reason,body.idempotency_key)
@app.get('/api/inventory/low-stock')
async def low_stock(): return services.get_low_stock()
@app.get('/api/orders')
async def orders(): return services.get_recent_orders(50)
@app.get('/api/orders/{oid}/receipt')
async def receipt(oid:int): return services.get_receipt(oid)
@app.get('/api/customers')
async def customers(): return {'customers':rows('SELECT id,name FROM customers ORDER BY name')}
@app.get('/api/customers/{cid}/history')
async def history(cid:int): return services.get_purchase_history(cid)
@app.get('/api/suppliers')
async def suppliers(): return {'suppliers':rows('SELECT * FROM suppliers')}
@app.get('/api/suppliers/reorder-drafts')
async def drafts(): return services.get_reorder_drafts()
@app.get('/api/mcp/logs')
async def logs(after:int=0): return {'logs':rows('SELECT * FROM mcp_logs WHERE id>? ORDER BY id DESC LIMIT 200',(after,))}
@app.get('/api/mcp/status')
async def status(): return {'servers':app.state.hub.status}
@app.get('/api/health')
async def health():
    import os
    servers=app.state.hub.status if hasattr(app.state,'hub') else {}
    return {'status':'ok','sarvam_configured':bool(os.getenv('SARVAM_API_KEY','').strip()),'database':'ok','mcp_servers':sum(1 for s in servers.values() if s.get('status')=='connected'),'mcp_total':len(servers)}
@app.get('/api/dashboard')
async def dashboard():
    return {**rows("SELECT COALESCE(SUM(total_paise),0) AS revenue_paise,COUNT(*) AS completed_orders FROM orders WHERE status='COMPLETED'")[0], 'available_products':rows('SELECT count(*) AS n FROM products WHERE stock>0')[0]['n'],'low_stock':services.get_low_stock()['products'],'recent_orders':services.get_recent_orders(5)['orders'],'pending_drafts':services.get_reorder_drafts()['drafts']}

from .voice import router as voice_router
app.include_router(voice_router)
