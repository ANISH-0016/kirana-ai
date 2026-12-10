"""Real SQLite + real MCP integration tests. Only the provider is explicitly mocked."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import pytest

from backend import db as database
from backend.db import seed, rows, db
from backend.services import calculate_bill, commit_order, adjust_stock
from backend.agent import Agent, session, save
from backend.mcp_client import MCPHub

@pytest.fixture(autouse=True)
def isolated_db(tmp_path,monkeypatch):
    path=tmp_path/'test.db'
    monkeypatch.setattr(database,'DB_PATH',path)
    import backend.mcp_client as mc
    monkeypatch.setattr(mc,'DB_PATH',path)
    monkeypatch.setenv('KIRANA_DB',str(path))
    seed()

def stock(pid): return rows('SELECT stock FROM products WHERE id=?',(pid,))[0]['stock']

class MockModel:
    """Scripted model responses for deterministic integration testing, never used by the app."""
    def __init__(self,responses): self.responses=iter(responses)
    async def complete(self,messages,tools=None,max_tokens=512):
        calls=next(self.responses)
        return {'choices':[{'message':{'role':'assistant','tool_calls':[{'id':f'test{i}','type':'function','function':{'name':n,'arguments':json.dumps(a)}} for i,(n,a) in enumerate(calls)]}}]}

def mocked_intent(items,action='replace',language='English'):
    return MockModel([[('agent__interpret_order',{'action':action,'items':[{'query':q,'quantity':qty,'previous_purchase':previous} for q,qty,previous in items],'language':language,'reply':''})]])

def test_seed_and_money():
    seed()
    assert len(rows('SELECT * FROM products'))==40
    assert len(rows('SELECT * FROM customers'))==8
    assert len(rows('SELECT * FROM orders'))==25
    assert len(rows('SELECT * FROM suppliers'))==5
    assert calculate_bill([{'product_id':1,'quantity':2},{'product_id':2,'quantity':1},{'product_id':4,'quantity':1}])['total_paise']==6600
    for quantity in (0,-1,1.5,True):
        with pytest.raises(ValueError): calculate_bill([{'product_id':1,'quantity':quantity}])

def test_official_demo_real_mcp_mocked_model():
    async def run():
        hub=MCPHub();await hub.start()
        try:
            assert set(hub.sessions)=={'inventory','billing','customer','supplier'}
            assert len(hub.schemas)==17
            model=mocked_intent([('Maggi',2,False),('doodh',1,False),('biscuit',1,True)],language='Hinglish')
            agent=Agent(hub,model);r=agent.create(1);sid=r['session_id']
            r=await agent.chat(sid,'Bhaiya, 2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha.')
            assert r['state']=='AWAITING_SUBSTITUTION'
            assert r['pending_substitution']['name']=='Good Day'
            assert r['pending_substitution']['alternatives'][0]['id']==4
            assert [stock(i) for i in (1,2,4)]==[6,15,25]
            with pytest.raises(ValueError): await agent.confirm(sid,r['cart_version'],'invalid-token')
            with pytest.raises(ValueError): await agent.substitute(sid,r['cart_version'],6)
            r=await agent.substitute(sid,r['cart_version'],4)
            assert r['cart']['total_paise']==6600
            assert [stock(i) for i in (1,2,4)]==[6,15,25]
            version,token=r['cart_version'],r['confirmation_token']
            r=await agent.confirm(sid,version,token)
            assert r['state']=='COMPLETED'
            assert [stock(i) for i in (1,2,4)]==[4,14,24]
            again=await agent.confirm(sid,version,token)
            assert again['receipt']['id']==r['receipt']['id']
            assert len(rows('SELECT * FROM orders'))==26
            assert [stock(i) for i in (1,2,4)]==[4,14,24]
            drafts=await hub.call('supplier__get_reorder_drafts',{})
            assert next(d for d in drafts['drafts'] if d['product_id']==1)['quantity']==44
            history=await hub.call('customer__get_purchase_history',{'customer_id':1})
            assert history['orders'][0]['total_paise']==6600
            logs=rows('SELECT * FROM mcp_logs')
            assert {l['server'] for l in logs}=={'inventory','billing','customer','supplier'}
            assert all(l['latency_ms']>0 for l in logs)
            assert token not in json.dumps(logs)
            assert all('confirmation_token' not in str(t) for t in model.responses)
        finally: await hub.close()
        # Fresh process reads durable state after server shutdown.
        result=subprocess.run([sys.executable,'-c','from backend.db import rows; print(rows("SELECT COUNT(*) AS n FROM orders")[0]["n"])'],capture_output=True,text=True,check=True)
        assert result.stdout.strip()=='26'
    asyncio.run(run())

def test_unfamiliar_cart_cancel_and_customer_isolation():
    async def run():
        hub=MCPHub();await hub.start()
        try:
            agent=Agent(hub,mocked_intent([('haldi',3,False),('toor dal',2,False)]))
            sid=agent.create(2)['session_id']
            r=await agent.chat(sid,'3 turmeric packets and two toor dal please')
            assert r['cart']['total_paise']==40500
            token=r['confirmation_token'];version=r['cart_version']
            await agent.cancel(sid,version)
            with pytest.raises(ValueError): await agent.confirm(sid,version,token)
            assert stock(35)==14 and stock(10)==10
            agent.provider=MockModel([[('customer__get_purchase_history',{'customer_id':1})]])
            sid=agent.create(2)['session_id']
            r=await agent.chat(sid,'What did I buy last time?')
            assert r['state']=='FAILED'
            assert not rows('SELECT * FROM mcp_logs WHERE session_id=?',(sid,))
        finally: await hub.close()
    asyncio.run(run())

def ready_cart(items):
    a=Agent(None);sid=a.create(1)['session_id'];s=session(sid)
    s.update(pending_cart=items,approved_quote=calculate_bill(items),state='AWAITING_CONFIRMATION',confirmation_hash=hashlib.sha256(b'trusted-test-token').hexdigest(),confirmation_expires=time.time()+60,cart_version=1)
    save(s)
    return sid

@pytest.mark.parametrize('change',["UPDATE products SET price_paise=1500 WHERE id=1","UPDATE products SET stock=0 WHERE id=1"])
def test_price_and_stock_race_roll_back(change):
    sid=ready_cart([{'product_id':1,'quantity':2},{'product_id':2,'quantity':1}])
    with db() as c: c.execute(change)
    with pytest.raises(ValueError): commit_order(sid,1,'trusted-test-token',f'{sid}:1')
    assert len(rows('SELECT * FROM orders'))==25
    assert stock(2)==15
    assert len(rows('SELECT * FROM stock_movements'))==0

def test_stale_confirmation_and_stock_adjustment():
    sid=ready_cart([{'product_id':1,'quantity':1}])
    with pytest.raises(ValueError): commit_order(sid,0,'trusted-test-token',f'{sid}:0')
    with pytest.raises(ValueError): commit_order(sid,1,'wrong-token',f'{sid}:1')
    with pytest.raises(ValueError): adjust_stock(1,-7,'test','adjust-1')
    assert stock(1)==6
    adjust_stock(1,2,'delivery','adjust-2');adjust_stock(1,2,'delivery','adjust-2')
    assert stock(1)==8

def test_concurrent_confirmation_once():
    from concurrent.futures import ThreadPoolExecutor
    sid=ready_cart([{'product_id':1,'quantity':2}])
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts=list(pool.map(lambda _:commit_order(sid,1,'trusted-test-token',f'{sid}:1'),range(2)))
    assert receipts[0]['id']==receipts[1]['id']
    assert stock(1)==4 and len(rows('SELECT * FROM orders'))==26

def test_mid_transaction_failure_rolls_back_and_expiry():
    sid=ready_cart([{'product_id':1,'quantity':2},{'product_id':2,'quantity':1}])
    with db() as c:
        c.execute("CREATE TRIGGER injected_failure BEFORE INSERT ON stock_movements WHEN NEW.product_id=2 BEGIN SELECT RAISE(ABORT,'test failure'); END")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError): commit_order(sid,1,'trusted-test-token',f'{sid}:1')
    assert stock(1)==6 and stock(2)==15
    assert len(rows('SELECT id FROM orders'))==25
    assert rows('SELECT * FROM stock_movements')==[]
    s=session(sid);s['confirmation_expires']=0;save(s)
    with pytest.raises(ValueError,match='expired'): commit_order(sid,1,'trusted-test-token',f'{sid}:1')

def test_modification_rejection_and_ambiguity():
    async def run():
        hub=MCPHub();await hub.start()
        try:
            agent=Agent(hub,mocked_intent([('Maggi',2,False),('milk',1,False)]))
            sid=agent.create(1)['session_id'];first=await agent.chat(sid,'2 Maggi and one milk')
            agent.provider=mocked_intent([('Maggi',3,False)],action='set')
            second=await agent.chat(sid,'Make Maggi three')
            assert second['cart']['total_paise']==7000
            assert len(second['cart']['items'])==2
            with pytest.raises(ValueError): await agent.confirm(sid,first['cart_version'],first['confirmation_token'])
            agent.provider=mocked_intent([('Good Day',1,False)],action='add')
            pending=await agent.chat(sid,'Add Good Day')
            assert pending['state']=='AWAITING_SUBSTITUTION'
            rejected=await agent.substitute(sid,pending['cart_version'],None)
            assert rejected['state']=='AWAITING_CLARIFICATION' and not rejected['confirmation_required']
            assert stock(1)==6
            agent.provider=mocked_intent([('biscuit',1,False)])
            ambiguous=await agent.chat(sid,'one biscuit')
            assert ambiguous['state']=='AWAITING_CLARIFICATION'
            assert len(ambiguous['unresolved_items'][0]['choices'])==3
            assert not ambiguous['confirmation_required']
        finally: await hub.close()
    asyncio.run(run())

def test_api_routes_and_persisted_session():
    from fastapi.testclient import TestClient
    from backend.app import app
    with TestClient(app) as client:
        for path in ('/api/health','/api/products','/api/inventory/low-stock','/api/orders','/api/orders/25/receipt','/api/customers','/api/customers/1/history','/api/suppliers','/api/suppliers/reorder-drafts','/api/dashboard','/api/mcp/logs','/api/mcp/status'):
            assert client.get(path).status_code==200,path
        assert all(s['status']=='connected' for s in client.get('/api/mcp/status').json()['servers'].values())
        sid=client.post('/api/agent/sessions',json={'customer_id':1}).json()['session_id']
        app.state.agent.provider=mocked_intent([('namak',2,False)])
        result=client.post('/api/agent/chat',json={'session_id':sid,'message':'Do namak'}).json()
        assert result['cart']['total_paise']==5600
        assert client.get('/api/agent/events/'+sid).json()['events']
        restored=client.get('/api/agent/sessions/'+sid).json()
        assert restored['cart']==result['cart'] and restored['confirmation_token'] is None
        refreshed=client.post('/api/agent/sessions/'+sid+'/quote',json={}).json()
        assert refreshed['confirmation_token']!=result['confirmation_token']
        body={'session_id':sid,'cart_version':refreshed['cart_version'],'confirmation_token':refreshed['confirmation_token']}
        committed=client.post('/api/agent/confirm',json=body)
        assert committed.status_code==200 and committed.json()['state']=='COMPLETED'
        assert client.post('/api/agent/confirm',json=body).json()['receipt']['id']==committed.json()['receipt']['id']
    with TestClient(app) as restarted:
        assert restarted.get('/api/agent/sessions/'+sid).json()['state']=='COMPLETED'
        assert stock(6)==1
