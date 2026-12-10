"""Live Sarvam end-to-end checks against an isolated synthetic database."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
# Isolated DB, never resets the user's running store.
temp=tempfile.TemporaryDirectory(prefix='kirana-live-')
os.environ['KIRANA_DB']=str(Path(temp.name)/'live.db')
from backend.db import seed,rows
from backend.agent import Agent
from backend.mcp_client import MCPHub

async def main():
    seed();hub=MCPHub();await hub.start()
    try:
        agent=Agent(hub)
        s=agent.create(1)
        s=await agent.chat(s['session_id'],'Bhaiya, 2 Maggi, ek doodh aur woh wala biscuit jo pichli baar liya tha.')
        print('Demo state:',s['state']);print('Reply:',s['reply'])
        print('Resolved intent:',json.dumps({'cart':s['cart'],'unresolved':s['unresolved_items']},ensure_ascii=False))
        assert s['state']=='AWAITING_SUBSTITUTION',s['reply']
        assert s['pending_substitution']['name']=='Good Day'
        assert s['pending_substitution']['alternatives'][0]['id']==4
        assert [r['stock'] for r in rows('SELECT stock FROM products WHERE id IN (1,2,4) ORDER BY id')]==[6,15,25]
        s=await agent.substitute(s['session_id'],s['cart_version'],4)
        print('Validated cart:',json.dumps(s['cart'],ensure_ascii=False))
        assert s['cart']['total_paise']==6600
        sid,version,token=s['session_id'],s['cart_version'],s['confirmation_token']
        s=await agent.confirm(sid,version,token)
        await agent.confirm(sid,version,token)
        assert [r['stock'] for r in rows('SELECT stock FROM products WHERE id IN (1,2,4) ORDER BY id')]==[4,14,24]
        assert len(rows('SELECT id FROM orders'))==26
        assert rows('SELECT quantity FROM reorder_drafts WHERE product_id=1')[0]['quantity']==44
        assert {r['server'] for r in rows('SELECT DISTINCT server FROM mcp_logs WHERE session_id=?',(sid,))}=={'inventory','billing','customer','supplier'}
        print('LIVE DEMO PASSED: ₹66; stock 4/14/24; one sale; supplier draft; four MCP servers.')
        print('Provider usage:',json.dumps(s['usage']))
        s=agent.create(2)
        s=await agent.chat(s['session_id'],'Please make a bill for 3 Everest Turmeric 100g and 2 Toor Dal 1kg.')
        print('Unfamiliar order:',s['state'],s['reply'])
        print('Unfamiliar cart:',json.dumps(s['cart'],ensure_ascii=False))
        assert s['state']=='AWAITING_CONFIRMATION',s['reply']
        assert s['cart']['total_paise']==40500
        await agent.cancel(s['session_id'],s['cart_version'])
        assert rows('SELECT stock FROM products WHERE id=35')[0]['stock']==14
        print('LIVE UNFAMILIAR ORDER PASSED: ₹405; cancellation preserved stock.')
        s=agent.create(3)
        s=await agent.chat(s['session_id'],'दो किलो चीनी और एक टाटा नमक का बिल बनाओ।')
        assert s['state']=='AWAITING_CONFIRMATION',s['reply']
        assert s['cart']['total_paise']==11800,s['cart']
        print('LIVE HINDI ORDER PASSED:',s['reply'])
        s=await agent.chat(s['session_id'],'चीनी की मात्रा तीन कर दो।')
        print('Hindi modification:',s['state'],s['reply'])
        assert s['cart']['total_paise']==16300,s['cart']
        assert len(s['cart']['items'])==2
        await agent.cancel(s['session_id'],s['cart_version'])
        print('LIVE HINDI MODIFICATION PASSED: ₹163; other cart item retained.')
    finally: await hub.close()

if __name__=='__main__':
    try: asyncio.run(main())
    finally: temp.cleanup()
