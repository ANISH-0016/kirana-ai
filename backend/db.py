import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
DB_PATH = Path(os.environ.get('KIRANA_DB', str(ROOT / 'data' / 'kirana.db'))).resolve()

@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=10000')
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def rows(sql, params=()):
    with db() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]

def one(sql, params=()):
    result = rows(sql, params)
    if not result:
        raise ValueError('Record not found')
    return result[0]

def init_db():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL, price_paise INTEGER NOT NULL CHECK(price_paise>=0), stock INTEGER NOT NULL CHECK(stock>=0), threshold INTEGER NOT NULL CHECK(threshold>=0), target INTEGER NOT NULL CHECK(target>=threshold));
CREATE TABLE IF NOT EXISTS product_aliases(alias TEXT NOT NULL, product_id INTEGER REFERENCES products(id), PRIMARY KEY(alias,product_id));
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, preferences TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), total_paise INTEGER NOT NULL CHECK(total_paise>=0), status TEXT NOT NULL DEFAULT 'COMPLETED', idempotency_key TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id), product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity>0), price_paise INTEGER NOT NULL CHECK(price_paise>=0));
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS supplier_products(supplier_id INTEGER REFERENCES suppliers(id), product_id INTEGER REFERENCES products(id), PRIMARY KEY(supplier_id,product_id));
CREATE TABLE IF NOT EXISTS reorder_drafts(id INTEGER PRIMARY KEY, supplier_id INTEGER NOT NULL REFERENCES suppliers(id), product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity>0), message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING', created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
CREATE UNIQUE INDEX IF NOT EXISTS pending_drafts ON reorder_drafts(product_id) WHERE status='PENDING';
CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), delta INTEGER NOT NULL, reason TEXT NOT NULL, order_id INTEGER REFERENCES orders(id), idempotency_key TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
CREATE TABLE IF NOT EXISTS agent_sessions(id TEXT PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), pending_cart TEXT NOT NULL DEFAULT '[]', unresolved_items TEXT NOT NULL DEFAULT '[]', pending_substitution TEXT, cart_version INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'IDLE', approved_quote TEXT, confirmation_hash TEXT, confirmation_expires REAL, completed_order_id INTEGER REFERENCES orders(id), messages TEXT NOT NULL DEFAULT '[]', usage TEXT NOT NULL DEFAULT '[]', alerts TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS mcp_logs(id INTEGER PRIMARY KEY, session_id TEXT, server TEXT NOT NULL, tool TEXT NOT NULL, arguments TEXT NOT NULL, result TEXT NOT NULL, status TEXT NOT NULL, latency_ms REAL NOT NULL, timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
''')
        if 'language' not in {r['name'] for r in c.execute('PRAGMA table_info(agent_sessions)')}:
            c.execute("ALTER TABLE agent_sessions ADD COLUMN language TEXT NOT NULL DEFAULT 'English'")

PRODUCTS = [
('Maggi 70g','Noodles',1400,6,5,48,'maggi,noodles,मैगी'),
('Amul Milk 500ml','Dairy',2800,15,5,30,'doodh,dudh,milk,दूध'),
('Good Day','Biscuits',2000,0,5,30,'good day,गुड डे'),
('Parle-G','Biscuits',1000,25,5,48,'parle g,पारले जी'),
('Marie Gold','Biscuits',1500,12,5,24,'marie,मैरी'),
('Tata Salt','Essentials',2800,3,5,24,'namak,salt,नमक'),
('Aashirvaad Atta 1kg','Flour',6500,20,5,30,'atta,आटा'),
('Sugar 1kg','Essentials',4500,18,5,30,'chini,sugar,चीनी'),
('Basmati Rice 1kg','Rice',11000,16,5,30,'chawal,rice,चावल'),
('Toor Dal 1kg','Pulses',15000,10,4,20,'arhar,toor dal,दाल'),
('Moong Dal 1kg','Pulses',12500,12,4,20,'moong,मूंग'),
('Masoor Dal 1kg','Pulses',9500,14,4,20,'masoor,मसूर'),
('Fortune Oil 1L','Oil',14500,9,4,20,'tel,oil,तेल'),
('Saffola Oil 1L','Oil',16500,8,4,20,'saffola'),
('Amul Butter 100g','Dairy',6000,12,4,24,'butter,makkhan,मक्खन'),
('Amul Curd 200g','Dairy',2500,10,4,20,'dahi,curd,दही'),
('Amul Cheese 200g','Dairy',13000,7,3,15,'cheese'),
('Tata Tea 250g','Tea',13500,15,4,24,'chai,tea,चाय'),
('Bru Coffee 50g','Coffee',12500,9,3,18,'coffee,कॉफी'),
('Red Label 250g','Tea',14500,10,4,24,'red label'),
('Surf Excel 500g','Laundry',7500,18,5,30,'surf,detergent'),
('Rin Bar 250g','Laundry',2500,20,5,36,'rin'),
('Vim Bar 200g','Cleaning',2000,20,5,36,'vim'),
('Lizol 500ml','Cleaning',10500,8,3,18,'lizol'),
('Dettol Soap 75g','Personal care',4000,20,5,36,'sabun,soap,साबुन'),
('Lux Soap 100g','Personal care',3500,18,5,36,'lux'),
('Colgate 100g','Personal care',6500,16,5,24,'toothpaste,colgate'),
('Clinic Plus 80ml','Personal care',6000,10,3,20,'shampoo'),
('Lays Classic 26g','Snacks',2000,22,5,40,'chips,lays'),
('Kurkure 40g','Snacks',2000,20,5,40,'kurkure'),
('Haldiram Bhujia 200g','Snacks',5500,14,4,24,'bhujia,namkeen'),
('Britannia Bread 400g','Bakery',4500,10,3,18,'bread,ब्रेड'),
('Kissan Jam 200g','Spreads',8500,8,3,15,'jam'),
('Kissan Ketchup 200g','Sauces',6000,10,3,20,'ketchup,sauce'),
('Everest Turmeric 100g','Spices',3500,14,4,24,'haldi,हल्दी'),
('Everest Chilli 100g','Spices',4500,12,4,24,'mirchi,मिर्च'),
('MDH Garam Masala 100g','Spices',8500,10,3,18,'masala'),
('Bisleri Water 1L','Drinks',2000,30,8,60,'pani,water,पानी'),
('Frooti 200ml','Drinks',1000,24,6,48,'frooti,juice'),
('Yippee Noodles 70g','Noodles',1500,20,5,36,'yippee')]

def seed():
    init_db()
    with db() as c:
        for i, (name, category, price, stock, threshold, target, aliases) in enumerate(PRODUCTS,1):
            c.execute('INSERT OR IGNORE INTO products VALUES(?,?,?,?,?,?,?)',(i,name,category,price,stock,threshold,target))
            for alias in aliases.split(',') + (['biscuit','biscuits','बिस्कुट'] if category=='Biscuits' else []):
                c.execute('INSERT OR IGNORE INTO product_aliases VALUES(?,?)',(alias,i))
        for i,name in enumerate(['Rahul','Priya','Amit','Neha','Suresh','Meena','Vikram','Anita'],1):
            c.execute('INSERT OR IGNORE INTO customers VALUES(?,?,?)',(i,name,json.dumps({'note':'Synthetic demo customer'})))
        for i,name in enumerate(['Sharma FMCG','City Dairy Supply','Gupta Grains','Fresh Pantry','Everyday Distributors'],1):
            c.execute('INSERT OR IGNORE INTO suppliers VALUES(?,?,?)',(i,name,f'demo-{i}@example.invalid'))
        for i,p in enumerate(PRODUCTS,1):
            supplier = 2 if p[1]=='Dairy' else 3 if p[1] in ['Rice','Pulses','Flour'] else (i%3)*2+1
            c.execute('INSERT OR IGNORE INTO supplier_products VALUES(?,?)',(supplier,i))
        for i in range(1,26):
            product_id=3 if i==25 else 7+i%34
            customer=1 if i==25 else 1+i%8
            price=PRODUCTS[product_id-1][2]
            cur=c.execute("INSERT OR IGNORE INTO orders(customer_id,total_paise,idempotency_key,created_at) VALUES(?,?,?,strftime('%Y-%m-%dT12:00:00Z','now',?))",(customer,price,f'seed-{i}',f'-{26-i} days'))
            if cur.rowcount:
                c.execute('INSERT INTO order_items(order_id,product_id,quantity,price_paise) VALUES(?,?,1,?)',(cur.lastrowid,product_id,price))
                # Historical imports predate the seeded opening stock; no stock deduction.

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--reset-demo', action='store_true')
    args=parser.parse_args()
    if args.reset_demo:
        for suffix in ('','-wal','-shm'):
            Path(str(DB_PATH)+suffix).unlink(missing_ok=True)
    seed()
    print('Demo database ready:', DB_PATH)
