import hashlib
import hmac
import json
import time
import re
from pydantic import BaseModel, Field, ConfigDict
from .db import db, one, rows

class Item(BaseModel):
    model_config = ConfigDict(extra='forbid')
    product_id: int = Field(gt=0, strict=True)
    quantity: int = Field(gt=0, le=1000, strict=True)

def normalize(items):
    if not items or len(items)>40:
        raise ValueError('Cart must contain 1 to 40 products')
    merged={}
    for raw in items:
        item=Item.model_validate(raw)
        merged[item.product_id]=merged.get(item.product_id,0)+item.quantity
        if merged[item.product_id]>1000:
            raise ValueError('Quantity limit exceeded')
    return [{'product_id':p,'quantity':q} for p,q in sorted(merged.items())]

def search_products(query: str):
    query=query.strip().lower()
    if not query:
        return {'products':[]}
    exact=rows('SELECT DISTINCT p.* FROM products p LEFT JOIN product_aliases a ON p.id=a.product_id WHERE lower(p.name)=? OR lower(a.alias)=?',(query,query))
    partial=exact or rows('SELECT DISTINCT p.* FROM products p LEFT JOIN product_aliases a ON p.id=a.product_id WHERE instr(lower(p.name),?)>0 OR instr(lower(a.alias),?)>0 LIMIT 12',(query,query))
    if not partial:
        aliases=rows('SELECT a.alias,p.* FROM product_aliases a JOIN products p ON p.id=a.product_id')
        matches=[p for p in aliases if re.search(r'(?<!\w)'+re.escape(p['alias'])+r'(?!\w)',query)]
        if matches:
            longest=max(len(p['alias']) for p in matches)
            partial=list({p['id']:{k:v for k,v in p.items() if k!='alias'} for p in matches if len(p['alias'])==longest}.values())
    return {'products':partial}

def get_product_details(product_id: int):
    return one('SELECT * FROM products WHERE id=?',(product_id,))

def check_stock(items: list[Item]):
    return {'items':[dict(get_product_details(i['product_id']),requested=i['quantity'],available=get_product_details(i['product_id'])['stock']>=i['quantity']) for i in normalize(items)]}

def find_alternatives(product_id: int, quantity: int=1):
    if quantity<1: raise ValueError('Quantity must be positive')
    p=get_product_details(product_id)
    return {'products':rows('SELECT * FROM products WHERE category=? AND id<>? AND stock>=? ORDER BY price_paise,id LIMIT 5',(p['category'],product_id,quantity))}

def get_low_stock():
    return {'products':rows('SELECT *,target-stock AS reorder_quantity FROM products WHERE stock<=threshold ORDER BY stock,id')}

def adjust_stock(product_id: int, delta: int, reason: str, idempotency_key: str):
    if not delta or not reason.strip() or not idempotency_key: raise ValueError('Delta, reason and idempotency key required')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        previous=c.execute('SELECT * FROM stock_movements WHERE idempotency_key=?',(idempotency_key,)).fetchone()
        if previous:
            if previous['product_id']!=product_id or previous['delta']!=delta: raise ValueError('Idempotency key conflict')
            return dict(previous)
        if c.execute('UPDATE products SET stock=stock+? WHERE id=? AND stock+?>=0',(delta,product_id,delta)).rowcount!=1:
            raise ValueError('Unknown product or insufficient stock')
        c.execute('INSERT INTO stock_movements(product_id,delta,reason,idempotency_key) VALUES(?,?,?,?)',(product_id,delta,reason,idempotency_key))
    return get_product_details(product_id)

def quote_on(c, items):
    lines=[]
    for i in normalize(items):
        p=c.execute('SELECT * FROM products WHERE id=?',(i['product_id'],)).fetchone()
        if not p: raise ValueError('Unknown product')
        if p['stock']<i['quantity']: raise ValueError(f"Insufficient stock: {p['name']}")
        lines.append({**i,'name':p['name'],'price_paise':p['price_paise'],'total_paise':p['price_paise']*i['quantity']})
    return {'items':lines,'total_paise':sum(i['total_paise'] for i in lines)}

def calculate_bill(items: list[Item]):
    with db() as c: return quote_on(c,items)

def commit_order(session_id: str, cart_version: int, confirmation_token: str, idempotency_key: str):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        s=c.execute('SELECT * FROM agent_sessions WHERE id=?',(session_id,)).fetchone()
        if not s: raise ValueError('Session not found')
        expected=f'{session_id}:{cart_version}'
        if idempotency_key!=expected: raise ValueError('Invalid idempotency key')
        digest=hashlib.sha256(confirmation_token.encode()).hexdigest()
        if not s['confirmation_hash'] or not hmac.compare_digest(digest,s['confirmation_hash']):
            raise ValueError('Trusted confirmation required')
        if s['cart_version']!=cart_version: raise ValueError('Cart changed; review the latest bill')
        existing=c.execute('SELECT id FROM orders WHERE idempotency_key=?',(expected,)).fetchone()
        if existing: order_id=existing['id']
        else:
            if s['state']!='AWAITING_CONFIRMATION' or s['confirmation_expires']<time.time():
                raise ValueError('Confirmation expired or session not ready')
            if json.loads(s['unresolved_items']) or s['pending_substitution']: raise ValueError('Resolve all items first')
            cart=json.loads(s['pending_cart'])
            quote=quote_on(c,cart)
            if quote!=json.loads(s['approved_quote']): raise ValueError('Prices changed; request a new quote')
            c.execute("UPDATE agent_sessions SET state='COMMITTING' WHERE id=?",(session_id,))
            order_id=c.execute('INSERT INTO orders(customer_id,total_paise,idempotency_key) VALUES(?,?,?)',(s['customer_id'],quote['total_paise'],expected)).lastrowid
            for i in quote['items']:
                c.execute('INSERT INTO order_items(order_id,product_id,quantity,price_paise) VALUES(?,?,?,?)',(order_id,i['product_id'],i['quantity'],i['price_paise']))
                if c.execute('UPDATE products SET stock=stock-? WHERE id=? AND stock>=?',(i['quantity'],i['product_id'],i['quantity'])).rowcount!=1: raise ValueError('Stock changed')
                c.execute('INSERT INTO stock_movements(product_id,delta,reason,order_id,idempotency_key) VALUES(?,?,?,?,?)',(i['product_id'],-i['quantity'],'SALE',order_id,f"{expected}:{i['product_id']}"))
            c.execute("UPDATE agent_sessions SET state='COMPLETED',completed_order_id=? WHERE id=?",(order_id,session_id))
    return get_receipt(order_id)

def get_receipt(order_id: int):
    order=one('SELECT o.*,c.name AS customer_name FROM orders o LEFT JOIN customers c ON c.id=o.customer_id WHERE o.id=?',(order_id,))
    order['items']=rows('SELECT oi.product_id,p.name,oi.quantity,oi.price_paise,oi.quantity*oi.price_paise AS total_paise FROM order_items oi JOIN products p ON p.id=oi.product_id WHERE order_id=?',(order_id,))
    return order

def get_recent_orders(limit: int=10):
    return {'orders': rows('SELECT o.*,c.name AS customer_name FROM orders o LEFT JOIN customers c ON c.id=o.customer_id ORDER BY o.id DESC LIMIT ?',(max(1,min(limit,50)),))}

def find_customer(query: str):
    return {'customers':rows('SELECT id,name FROM customers WHERE instr(lower(name),lower(?))>0 LIMIT 8',(query,))}

def get_purchase_history(customer_id: int, limit: int=5):
    orders=rows("SELECT id,created_at,total_paise FROM orders WHERE customer_id=? AND status='COMPLETED' ORDER BY id DESC LIMIT ?",(customer_id,max(1,min(limit,5))))
    for o in orders: o['items']=get_receipt(o['id'])['items']
    return {'orders':orders}

def get_frequent_products(customer_id: int):
    return {'products':rows("SELECT p.id,p.name,SUM(i.quantity) AS purchased FROM orders o JOIN order_items i ON i.order_id=o.id JOIN products p ON p.id=i.product_id WHERE o.customer_id=? AND o.status='COMPLETED' GROUP BY p.id ORDER BY purchased DESC LIMIT 5",(customer_id,))}

def get_customer_preferences(customer_id: int):
    return {'preferences':json.loads(one('SELECT preferences FROM customers WHERE id=?',(customer_id,))['preferences'])}

def find_supplier(product_id: int):
    return {'suppliers':rows('SELECT s.id,s.name FROM suppliers s JOIN supplier_products sp ON sp.supplier_id=s.id WHERE sp.product_id=? ORDER BY s.id',(product_id,))}

def draft_reorder_message(product_id: int, supplier_id: int):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        p=c.execute('SELECT * FROM products WHERE id=?',(product_id,)).fetchone()
        if not p or p['stock']>p['threshold']: raise ValueError('Product is not low stock')
        if not c.execute('SELECT 1 FROM supplier_products WHERE supplier_id=? AND product_id=?',(supplier_id,product_id)).fetchone(): raise ValueError('Supplier does not carry product')
        quantity=p['target']-p['stock']
        if quantity<=0: raise ValueError('No reorder needed')
        message=f"Namaste, please supply {quantity} units of {p['name']}. Please confirm availability and delivery. — KIRANA OS"
        c.execute("INSERT INTO reorder_drafts(supplier_id,product_id,quantity,message) VALUES(?,?,?,?) ON CONFLICT(product_id) WHERE status='PENDING' DO UPDATE SET quantity=excluded.quantity,message=excluded.message",(supplier_id,product_id,quantity,message))
        return dict(c.execute("SELECT * FROM reorder_drafts WHERE product_id=? AND status='PENDING'",(product_id,)).fetchone())

def get_reorder_drafts():
    return {'drafts':rows('SELECT d.*,s.name AS supplier_name,p.name AS product_name FROM reorder_drafts d JOIN suppliers s ON s.id=d.supplier_id JOIN products p ON p.id=d.product_id ORDER BY d.id DESC')}
