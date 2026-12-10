import asyncio
import hashlib
import json
import secrets
import time
import uuid
from collections import defaultdict
from .db import db, one
from .provider import SarvamProvider
from .services import normalize

SYSTEM='You are KIRA, a friendly and intelligent multilingual Indian shopkeeper. Speak naturally and concisely. Answer ordinary questions in one to three short sentences. Use real tools for business facts. Explain technical details only when requested. Never invent information. Avoid reading raw identifiers, timestamps, paise values or unnecessary statistics aloud.'
JSON_FIELDS={'pending_cart','unresolved_items','pending_substitution','approved_quote','messages','usage','alerts'}

def localized(s,english,hindi,hinglish):
    return {'Hindi':hindi,'Hinglish':hinglish}.get(s.get('language'),english)

def session(sid):
    s=one('SELECT * FROM agent_sessions WHERE id=?',(sid,))
    for k in JSON_FIELDS: s[k]=json.loads(s[k]) if s[k] is not None else None
    return s

def save(s):
    fields=[k for k in s if k!='id']
    with db() as c:
        c.execute('UPDATE agent_sessions SET '+','.join(f'{k}=?' for k in fields)+' WHERE id=?',[(json.dumps(s[k],ensure_ascii=False) if s[k] is not None else None) if k in JSON_FIELDS else s[k] for k in fields]+[s['id']])

class Agent:
    def __init__(self,hub,provider=None):
        self.hub=hub
        self.provider=provider or SarvamProvider()
        self.locks=defaultdict(asyncio.Lock)

    def create(self,customer_id=None):
        if customer_id is not None: one('SELECT id FROM customers WHERE id=?',(customer_id,))
        sid=str(uuid.uuid4())
        with db() as c: c.execute('INSERT INTO agent_sessions(id,customer_id) VALUES(?,?)',(sid,customer_id))
        return self.response(session(sid),'How can I help with your order?')

    def response(self,s,reply='',token=None,ui_action=None):
        receipt=None
        if s['completed_order_id']:
            # Read-only UI rendering; agent actions always use MCP.
            from .services import get_receipt
            receipt=get_receipt(s['completed_order_id'])
        # Read-only presentation queries are separate from MCP-driven business actions.
        from .services import get_product_details
        display_items=[]
        for i in s['pending_cart']:
            p=get_product_details(i['product_id'])
            display_items.append({**i,'name':p['name'],'price_paise':p['price_paise']})
        return {'session_id':s['id'],'customer_id':s['customer_id'],'reply':reply,'state':s['state'],'cart':s['approved_quote'] or {'items':display_items,'total_paise':None},'pending_substitution':s['pending_substitution'],'unresolved_items':s['unresolved_items'],'confirmation_required':s['state']=='AWAITING_CONFIRMATION','cart_version':s['cart_version'],'confirmation_token':token,'receipt':receipt,'alerts':s['alerts'],'messages':s['messages'],'usage':s['usage'],'ui_action':ui_action}

    async def prepare(self,s,items,call):
        items=normalize(items)
        s.update(pending_cart=items,approved_quote=None,confirmation_hash=None,confirmation_expires=None,pending_substitution=None,unresolved_items=[],cart_version=s['cart_version']+1,state='RESOLVING_ORDER')
        stock=await call('inventory__check_stock',{'items':items})
        unavailable=[p for p in stock['items'] if not p['available']]
        if unavailable:
            p=unavailable[0]
            alternatives=(await call('inventory__find_alternatives',{'product_id':p['id'],'quantity':p['requested']}))['products']
            s['unresolved_items']=[{'product_id':p['id'],'quantity':p['requested']} for p in unavailable]
            s['pending_substitution']={'product_id':p['id'],'name':p['name'],'quantity':p['requested'],'alternatives':alternatives}
            s['state']='AWAITING_SUBSTITUTION' if alternatives else 'AWAITING_CLARIFICATION'
            save(s)
            return localized(s,f"{p['name']} has insufficient stock. Please approve an available substitute below or reject it to revise the order.",f"{p['name']} का स्टॉक कम है। नीचे विकल्प स्वीकार करें या ऑर्डर बदलने के लिए अस्वीकार करें।",f"{p['name']} ka stock kam hai. Neeche substitute approve karein ya order badalne ke liye reject karein."),None
        quote=await call('billing__calculate_bill',{'items':items})
        token=secrets.token_urlsafe(32)
        s.update(approved_quote=quote,state='AWAITING_CONFIRMATION',confirmation_hash=hashlib.sha256(token.encode()).hexdigest(),confirmation_expires=time.time()+900)
        save(s)
        amount=f"₹{quote['total_paise']/100:.2f}"
        return localized(s,f'Your bill is {amount}. Review the cart and confirm to complete the sale.',f'आपका बिल {amount} है। सामान जाँचकर ऑर्डर की पुष्टि करें।',f'Aapka bill {amount} hai. Cart check karke order confirm karein.'),token

    async def chat(self,sid,message):
        from .intent import Intent, TOOL, PROMPT
        async with self.locks[sid]:
            s=session(sid)
            if s['state'] in ('COMPLETED','CANCELLED'): raise ValueError('Start a new order to continue')
            if s['pending_substitution']: raise ValueError('Approve or reject the pending substitute first')
            s['messages']=(s['messages']+[{'role':'user','content':message}])[-12:]
            snapshot={key:s[key] for key in ('state','approved_quote','confirmation_hash','confirmation_expires','cart_version','pending_substitution','unresolved_items')}
            s.update(state='RESOLVING_ORDER',approved_quote=None,confirmation_hash=None,confirmation_expires=None,cart_version=s['cart_version']+1,alerts=[])
            save(s)
            calls=0
            async def call(name,args):
                nonlocal calls
                calls+=1
                if calls>12: raise ValueError('Tool limit reached. Please simplify the order or retry.')
                return await self.hub.call(name,args,sid)
            token=None
            ui_action=None
            try:
                context={'customer_id':s['customer_id'],'pending_cart':self.response(s)['cart']['items'],'unresolved_items':s['unresolved_items']}
                messages=[{'role':'system','content':SYSTEM+'\n'+PROMPT+'\nState: '+json.dumps(context,ensure_ascii=False,separators=(',',':'))},{'role':'user','content':message}]
                result=await self.provider.complete(messages,[TOOL])
                if result.get('usage'): s['usage']=(s['usage']+[result['usage']])[-30:]
                native=result['choices'][0]['message'].get('tool_calls',[])
                if len(native)!=1 or native[0]['function']['name']!='agent__interpret_order': raise ValueError('Could not interpret the order. Please retry with products and quantities.')
                intent=Intent.model_validate_json(native[0]['function']['arguments'])
                s['language']='Kannada' if any('\u0c80'<=char<='\u0cff' for char in message) else 'Hindi' if any('\u0900'<=char<='\u097f' for char in message) else intent.language
                if intent.action=='browse':
                    s.update(snapshot)
                    if s['state']=='RESOLVING_ORDER': s['state']='IDLE'
                    view=intent.ui or 'catalogue'
                    reply=localized(s,'Opening the market.','मार्केट खोल रही हूँ।','Market khol rahi hoon.')
                    ui_action={'route':'catalogue','view':view,'query':intent.query}
                elif intent.action=='cancel':
                    s.update(state='CANCELLED',pending_cart=[],unresolved_items=[],pending_substitution=None)
                    reply='Order cancelled. Inventory is unchanged.'
                elif intent.action=='clarify':
                    reply=intent.reply or 'Please specify the products and quantities.'
                    s.update(state='AWAITING_CLARIFICATION',unresolved_items=[{'clarification':reply}])
                else:
                    history=None
                    if intent.action in ('history','repeat') or any(i.previous_purchase for i in intent.items):
                        if s['customer_id'] is None: raise ValueError('Select a customer in a new order to retrieve purchase history.')
                        history=await call('customer__get_purchase_history',{'customer_id':s['customer_id'],'limit':5})
                    if intent.action=='history':
                        recent=history['orders']
                        reply='No completed purchases found.' if not recent else 'Most recent purchase: '+', '.join(f"{i['quantity']} × {i['name']}" for i in recent[0]['items'])+'.'
                        s['state']='IDLE'
                    elif intent.action=='repeat':
                        recent=history['orders']
                        if not recent:
                            reply='No previous order found.'
                            s['state']='IDLE'
                        else:
                            items=[{'product_id':i['product_id'],'quantity':i['quantity']} for i in recent[0]['items']]
                            reply,token=await self.prepare(s,items,call)
                    else:
                        if not intent.items: raise ValueError('Please specify at least one product.')
                        resolved=[];unresolved=[]
                        for item in intent.items:
                            found=(await call('inventory__search_products',{'query':item.query}))['products']
                            if item.previous_purchase:
                                candidate_ids={p['id'] for p in found}
                                matches=[]
                                for order in history['orders']:
                                    matches=[i for i in order['items'] if i['product_id'] in candidate_ids]
                                    if matches: break
                                if len(matches)==1:
                                    found=[p for p in found if p['id']==matches[0]['product_id']]
                                else: found=[]
                            if len(found)!=1:
                                unresolved.append({'query':item.query,'quantity':item.quantity,'choices':[{'id':p['id'],'name':p['name']} for p in found]})
                            else: resolved.append({'product_id':found[0]['id'],'quantity':item.quantity})
                        if unresolved:
                            s.update(state='AWAITING_CLARIFICATION',unresolved_items=unresolved,pending_cart=resolved if intent.action=='replace' else s['pending_cart'])
                            choices='; '.join(u['query']+(': '+', '.join(p['name'] for p in u['choices']) if u['choices'] else ' (no unique match)') for u in unresolved)
                            reply='Please clarify: '+choices+'. Include the full order when you reply.'
                        else:
                            cart={i['product_id']:i['quantity'] for i in s['pending_cart']} if intent.action in ('add','set','remove') else {}
                            for i in resolved:
                                pid=i['product_id']
                                if intent.action=='remove':
                                    if pid not in cart: raise ValueError('That product is not in the current cart.')
                                    cart[pid]=max(0,cart[pid]-i['quantity'])
                                elif intent.action=='set': cart[pid]=i['quantity']
                                else: cart[pid]=cart.get(pid,0)+i['quantity']
                            items=[{'product_id':pid,'quantity':qty} for pid,qty in cart.items() if qty>0]
                            if items: reply,token=await self.prepare(s,items,call)
                            else:
                                s.update(state='IDLE',pending_cart=[],unresolved_items=[])
                                reply='Your cart is empty.'
            except Exception as e:
                s.update(state='FAILED',approved_quote=None,confirmation_hash=None,confirmation_expires=None)
                reply=str(e) if isinstance(e,ValueError) else 'Unable to process the order. Please retry.'
                s['alerts']=[reply]
            s['messages'].append({'role':'assistant','content':reply})
            save(s)
            return self.response(s,reply,token,ui_action)

    async def substitute(self,sid,version,product_id):
        async with self.locks[sid]:
            s=session(sid)
            pending=s['pending_substitution']
            if not pending or version!=s['cart_version']: raise ValueError('No current substitution request')
            if product_id is None:
                s.update(pending_substitution=None,state='AWAITING_CLARIFICATION',cart_version=version+1)
                reply='Substitute rejected. Tell me which product to use or remove.'
                s['messages'].append({'role':'assistant','content':reply})
                save(s)
                return self.response(s,reply)
            if product_id not in [p['id'] for p in pending['alternatives']]: raise ValueError('Choose an offered alternative')
            items=[{'product_id':product_id if i['product_id']==pending['product_id'] else i['product_id'],'quantity':i['quantity']} for i in s['pending_cart']]
            async def call(n,a): return await self.hub.call(n,a,sid)
            reply,token=await self.prepare(s,items,call)
            s['messages'].append({'role':'assistant','content':reply})
            save(s)
            return self.response(s,reply,token)

    async def confirm(self,sid,version,token):
        async with self.locks[sid]:
            receipt=await self.hub.call('billing__commit_order',{'session_id':sid,'cart_version':version,'confirmation_token':token,'idempotency_key':f'{sid}:{version}'},sid)
            alerts=[]
            try:
                low=await self.hub.call('inventory__get_low_stock',{},sid)
                # Deterministic post-commit work is separate from the 12-call model-turn budget.
                for p in low['products']:
                    suppliers=await self.hub.call('supplier__find_supplier',{'product_id':p['id']},sid)
                    if suppliers['suppliers']:
                        await self.hub.call('supplier__draft_reorder_message',{'product_id':p['id'],'supplier_id':suppliers['suppliers'][0]['id']},sid)
                    else: alerts.append(f"No supplier mapped for {p['name']}")
            except Exception:
                alerts.append('Sale completed. Reorder drafting failed; confirm again to retry safely.')
            s=session(sid)
            s['alerts']=alerts
            amount=f"₹{receipt['total_paise']/100:.2f}"
            reply=localized(s,f"Order #{receipt['id']} completed. Total {amount}.",f"ऑर्डर #{receipt['id']} पूरा हुआ। कुल {amount}।",f"Order #{receipt['id']} poora hua. Total {amount}.")
            if not s['messages'] or s['messages'][-1].get('content')!=reply: s['messages'].append({'role':'assistant','content':reply})
            save(s)
            return self.response(s,reply)

    async def cancel(self,sid,version):
        async with self.locks[sid]:
            s=session(sid)
            if s['state']=='COMPLETED': raise ValueError('Completed orders cannot be cancelled')
            if version!=s['cart_version']: raise ValueError('Cart changed; refresh first')
            s.update(state='CANCELLED',pending_cart=[],pending_substitution=None,unresolved_items=[],approved_quote=None,confirmation_hash=None,confirmation_expires=None,cart_version=version+1)
            save(s)
            return self.response(s,'Order cancelled. Inventory is unchanged.')

    async def set_cart(self,sid,items):
        """Trusted catalogue cart edits. Quotes only; stock changes on confirmation."""
        async with self.locks[sid]:
            s=session(sid)
            if s['state'] in ('COMPLETED','CANCELLED'):
                raise ValueError('Start a new order to edit the cart')
            items=[i for i in items if i.get('quantity',0)>0]
            s.update(pending_substitution=None,unresolved_items=[],alerts=[])
            if not items:
                s.update(state='IDLE',pending_cart=[],approved_quote=None,confirmation_hash=None,confirmation_expires=None,cart_version=s['cart_version']+1)
                save(s)
                return self.response(s,'Your cart is empty.')
            async def call(n,a): return await self.hub.call(n,a,sid)
            reply,token=await self.prepare(s,items,call)
            if s['state']=='AWAITING_CONFIRMATION':
                reply=str(reply).replace('Review the cart and confirm to complete the sale.','Review the bill, then confirm.')
            s['messages'].append({'role':'assistant','content':reply})
            save(s)
            return self.response(s,reply,token)

    async def refresh_quote(self,sid):
        async with self.locks[sid]:
            s=session(sid)
            if s['state']!='AWAITING_CONFIRMATION': return self.response(s)
            async def call(n,a): return await self.hub.call(n,a,sid)
            reply,token=await self.prepare(s,s['pending_cart'],call)
            return self.response(s,reply,token)
