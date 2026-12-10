import {useEffect,useMemo,useRef,useState} from 'react'
import type {CSSProperties} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import {AlertTriangle,ArrowRight,Check,ChevronDown,Minus,Plus,RefreshCw,Search,ShoppingBag,ShoppingBasket,Sparkles,Store,Truck,X} from 'lucide-react'
import {api,useData,money,saveSession,loadSession,clearSession,type Session,type Product,type Customer,type Line} from './api'
import {Receipt} from './pages'
import {groupFor,GROUPS,initials} from './catalog'
import './market.css'

const packSize=(name:string)=>{const match=name.match(/(\d+(?:\.\d+)?\s?(?:g|kg|ml|l|L|g pack|pcs))/i);return match?match[1]:name.split(' ').slice(-1)[0]}

function ProductArt({product,compact=false}:{product:Product;compact?:boolean}){
  const group=groupFor(product.category)
  const Icon=group.Icon
  return <div className={'market-art'+(compact?' compact':'')} style={{background:group.wash,color:group.accent}} aria-hidden="true">
    <span className="art-ring"/>
    <span className="art-pack"><b>{initials(product.name)}</b><small>{packSize(product.name)}</small></span>
    <Icon size={compact?16:22} strokeWidth={1.6}/>
  </div>
}

export function Market(){
  const [params]=useSearchParams()
  const products=useData<{products:Product[]}>('/products',15000)
  const customers=useData<{customers:Customer[]}>('/customers')
  const [session,setSessionState]=useState<Session|undefined>(()=>loadSession())
  const [customer,setCustomer]=useState<number>(()=>loadSession()?.customer_id??1)
  const history=useData<{orders:{id:number;items:Line[]}[]}>(`/customers/${customer||1}/history`)
  const [q,setQ]=useState(params.get('q')||'')
  const [group,setGroup]=useState('')
  const [stock,setStock]=useState<'all'|'in'|'low'|'out'>('all')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const cartRef=useRef<HTMLElement|null>(null)
  const gridRef=useRef<HTMLElement|null>(null)

  useEffect(()=>{
    const view=params.get('view')
    if(view==='low_stock')setStock('low')
    if(view==='cart')requestAnimationFrame(()=>cartRef.current?.scrollIntoView({behavior:'smooth',block:'start'}))
  },[params])

  const setSession=(value:Session)=>{setSessionState(value);saveSession(value)}
  const all=products.data?.products||[]
  const productById=useMemo(()=>new Map(all.map(product=>[product.id,product])),[all])
  const cartLines=session?.cart.items||[]
  const cartCount=cartLines.reduce((sum,item)=>sum+item.quantity,0)

  useEffect(()=>{
    if(!all.length||params.get('view')!=='alternatives')return
    const query=(params.get('q')||'').toLowerCase()
    const match=all.find(product=>product.name.toLowerCase().includes(query))
    if(match){setGroup(groupFor(match.category).name);setQ('');setStock('in');setNotice(`Showing available ${groupFor(match.category).short.toLowerCase()} alternatives.`)}
  },[all,params])

  function visibleStock(product:Product){
    if(stock==='in')return product.stock>0
    if(stock==='low')return product.stock>0&&product.stock<=product.threshold
    if(stock==='out')return product.stock<=0
    return true
  }

  const filtered=useMemo(()=>all.filter(product=>{
    const matchesSearch=!q||product.name.toLowerCase().includes(q.toLowerCase())||product.category.toLowerCase().includes(q.toLowerCase())
    const matchesGroup=!group||groupFor(product.category).name===group
    return matchesSearch&&matchesGroup&&visibleStock(product)
  }),[all,q,group,stock])

  const groups=useMemo(()=>{
    const counts=new Map<string,number>()
    all.forEach(product=>{const name=groupFor(product.category).name;counts.set(name,(counts.get(name)||0)+1)})
    return [...counts.entries()].map(([name,count])=>({...GROUPS[name],count})).filter(item=>item.name&&item.Icon)
  },[all])

  const frequent=useMemo(()=>{
    const ids=new Set<number>()
    history.data?.orders.forEach(order=>order.items?.forEach(item=>ids.add(item.product_id)))
    return [...ids].map(id=>productById.get(id)).filter((product):product is Product=>Boolean(product)).slice(0,10)
  },[history.data,productById])

  const essentials=useMemo(()=>all.filter(product=>product.stock>0).slice(0,8),[all])

  async function ensureSession(){
    if(session&&!['COMPLETED','CANCELLED'].includes(session.state))return session
    const created=await api<Session>('/agent/sessions',{customer_id:customer||null})
    setSession(created)
    return created
  }

  async function mutate(items:{product_id:number;quantity:number}[]){
    setBusy(true);setError('');setNotice('')
    try{
      const current=await ensureSession()
      const result=await api<Session>('/cart/update',{session_id:current.session_id,items})
      setSession(result)
      if(result.pending_substitution)setNotice(`${result.pending_substitution.name} needs a substitute before billing.`)
      else if(result.receipt)setNotice(`Order #${result.receipt.id} confirmed. Stock and supplier drafts are updated.`)
      else setNotice('Cart updated from live stock.')
    }catch(e){setError(e instanceof Error?e.message:String(e))}
    finally{setBusy(false)}
  }

  function change(product:Product,delta:number){
    const existing=cartLines.find(item=>item.product_id===product.id)?.quantity||0
    const next=Math.max(0,Math.min(product.stock,existing+delta))
    if(delta>0&&existing>=product.stock){setNotice(`Only ${product.stock} ${product.stock===1?'unit':'units'} of ${product.name} are available.`);return}
    const items=cartLines.map(item=>({product_id:item.product_id,quantity:item.product_id===product.id?next:item.quantity})).filter(item=>item.quantity>0)
    if(next>0&&!cartLines.some(item=>item.product_id===product.id))items.push({product_id:product.id,quantity:next})
    void mutate(items)
  }

  async function confirmOrder(){
    if(!session?.confirmation_token)return
    setBusy(true);setError('');setNotice('')
    try{
      const result=await api<Session>('/agent/confirm',{session_id:session.session_id,cart_version:session.cart_version,confirmation_token:session.confirmation_token})
      setSession(result);setNotice(`Order #${result.receipt?.id||''} confirmed. One sale, one stock deduction.`)
    }catch(e){setError(e instanceof Error?e.message:String(e))}
    finally{setBusy(false)}
  }

  async function cancelOrder(){
    if(!session)return
    setBusy(true);setError('');setNotice('')
    try{
      const result=await api<Session>('/agent/cancel',{session_id:session.session_id,cart_version:session.cart_version})
      setSession(result);setNotice('Order cancelled. Inventory is unchanged.')
    }catch(e){setError(e instanceof Error?e.message:String(e))}
    finally{setBusy(false)}
  }

  async function chooseSubstitute(productId:number|null){
    if(!session)return
    setBusy(true);setError('');setNotice('')
    try{
      const result=await api<Session>('/agent/substitute',{session_id:session.session_id,cart_version:session.cart_version,product_id:productId})
      setSession(result);setNotice(productId?'Substitute approved and re-quoted.':'Substitute rejected. Update the cart.')
    }catch(e){setError(e instanceof Error?e.message:String(e))}
    finally{setBusy(false)}
  }

  function startNew(){
    clearSession();setSessionState(undefined);setNotice('New cart ready.');setError('')
  }

  function showAlternatives(product:Product){
    setGroup(groupFor(product.category).name);setStock('in');setQ('');setNotice(`Available alternatives near ${product.name}.`)
    requestAnimationFrame(()=>gridRef.current?.scrollIntoView({behavior:'smooth',block:'start'}))
  }

  const total=session?.cart.total_paise??cartLines.reduce((sum,item)=>sum+item.quantity*(productById.get(item.product_id)?.price_paise||item.price_paise||0),0)

  return <div className="market">
    <header className="market-head">
      <Link className="market-brand" to="/market"><span className="market-logo"><Store size={20}/></span><span><b>KIRANA</b> <em>MARKET</em><small>Your neighbourhood store</small></span></Link>
      <nav>
        <Link className="active" to="/market">Shop</Link>
        <Link to="/voice"><Sparkles size={15}/> Ask KIRA</Link>
        <Link to="/merchant">Merchant</Link>
      </nav>
      <div className="head-tools">
        <label className="market-customer"><span>For</span><select value={customer} disabled={Boolean(session)||busy} onChange={event=>setCustomer(Number(event.target.value))}><option value={0}>Walk-in</option>{customers.data?.customers.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select><ChevronDown size={13}/></label>
        <button className="cart-pill" type="button" onClick={()=>cartRef.current?.scrollIntoView({behavior:'smooth',block:'start'})}><ShoppingBag size={17}/> Cart <b>{cartCount}</b></button>
      </div>
    </header>

    <main>
      <section className="market-hero">
        <div>
          <p className="market-kicker">EVERYDAY ESSENTIALS · ONE CONVERSATION AWAY</p>
          <h1>Your neighbourhood market,<br/><span>now on speaking terms.</span></h1>
          <p>Shop by tap or talk. KIRA checks real shelves, remembers your regulars and bills only after you confirm.</p>
          <div className="hero-actions"><Link className="market-cta" to="/voice"><Sparkles size={17}/> Talk to KIRA</Link><button type="button" onClick={()=>gridRef.current?.scrollIntoView({behavior:'smooth'})}>Browse essentials <ArrowRight size={15}/></button></div>
        </div>
        <div className="hero-card">
          <span className="hero-badge">LIVE STOCK</span>
          <ProductArt product={all.find(product=>product.id===1)||{id:1,name:'Maggi 70g',category:'Noodles',price_paise:1400,stock:0,threshold:5,target:48}}/>
          <div><strong>{all.length?`${all.filter(product=>product.stock>0).length} products ready`:'Loading shelves'}</strong><small>Prices from the store database</small></div>
        </div>
      </section>

      <section className="market-search">
        <label><Search size={19}/><input aria-label="Search groceries" placeholder="Search groceries, brands or categories…" value={q} onChange={event=>setQ(event.target.value)}/></label>
        <div className="stock-filter" role="group" aria-label="Stock filter">
          {([['all','All'],['in','In stock'],['low','Low stock'],['out','Sold out']] as const).map(([value,label])=><button type="button" key={value} className={stock===value?'active':''} onClick={()=>setStock(value)}>{label}</button>)}
        </div>
      </section>

      <section className="market-categories" aria-label="Shop by category">
        <div className="market-section-head"><div><p className="market-kicker">SHOP BY CATEGORY</p><h2>What's on your list?</h2></div></div>
        <div className="category-rail">
          <button className={'category-card all'+(group===''?' active':'')} type="button" onClick={()=>setGroup('')}><span><ShoppingBasket size={21}/></span><b>All groceries</b><small>{all.length} products</small></button>
          {groups.map(item=>{const Icon=item.Icon;return <button key={item.name} type="button" className={'category-card'+(group===item.name?' active':'')} style={{'--accent':item.accent,'--wash':item.wash} as CSSProperties} onClick={()=>setGroup(group===item.name?'':item.name)}><span><Icon size={21}/></span><b>{item.name}</b><small>{item.count} products</small></button>})}
        </div>
      </section>

      {frequent.length>0&&<section className="market-section">
        <div className="market-section-head"><div><p className="market-kicker">YOUR FREQUENT PURCHASES</p><h2>Picked from real order history</h2></div><span className="section-note">Customer memory · live</span></div>
        <div className="product-rail">{frequent.map(product=><ProductCard key={product.id} product={product} quantity={cartLines.find(item=>item.product_id===product.id)?.quantity||0} busy={busy} onChange={change} onAlternatives={showAlternatives} compact/>)}</div>
      </section>}

      <section className="market-section" ref={gridRef}>
        <div className="market-section-head"><div><p className="market-kicker">{group?groupFor(all.find(product=>groupFor(product.category).name===group)?.category||'').short.toUpperCase():'EVERYDAY ESSENTIALS'}</p><h2>{q?`Results for “${q}”`:group||'Everything in the store'}</h2></div><span className="section-note">{filtered.length} products · prices include actual stock</span></div>
        {products.error?<div className="market-error"><AlertTriangle size={16}/><span>{products.error}</span><button type="button" onClick={products.retry}><RefreshCw size={14}/> Retry</button></div>:null}
        <div className="product-grid">{filtered.map(product=><ProductCard key={product.id} product={product} quantity={cartLines.find(item=>item.product_id===product.id)?.quantity||0} busy={busy} onChange={change} onAlternatives={showAlternatives}/>)}</div>
        {!filtered.length&&<div className="market-empty"><ShoppingBasket size={28}/><p>{products.loading?'Loading live shelves…':'No products match those filters.'}</p>{!products.loading&&<button type="button" onClick={()=>{setQ('');setGroup('');setStock('all')}}>Clear filters</button>}</div>}
      </section>

      {essentials.length>0&&!q&&!group&&<section className="market-section">
        <div className="market-section-head"><div><p className="market-kicker">EVERYDAY ESSENTIALS</p><h2>Quick picks for today</h2></div></div>
        <div className="product-rail">{essentials.map(product=><ProductCard key={product.id} product={product} quantity={cartLines.find(item=>item.product_id===product.id)?.quantity||0} busy={busy} onChange={change} onAlternatives={showAlternatives} compact/>)}</div>
      </section>}

      {error&&<div className="market-error"><AlertTriangle size={16}/><span>{error}</span><button type="button" onClick={()=>setError('')}><X size={14}/></button></div>}
      {notice&&<div className="market-notice"><Check size={15}/><span>{notice}</span><button type="button" onClick={()=>setNotice('')}><X size={14}/></button></div>}
    </main>

    <aside className="market-cart" ref={cartRef} aria-label="Shared cart">
      <div className="cart-head"><span><ShoppingBag size={17}/> Your cart</span><em>{session?session.state.replaceAll('_',' ').toLowerCase():'Not started'}</em></div>
      <div className="cart-body">
        {cartLines.length?cartLines.map(line=>{const product=productById.get(line.product_id);const name=product?.name||line.name||`Product ${line.product_id}`;return <div className="cart-item" key={line.product_id}>
          {product?<ProductArt product={product} compact/>:<span className="market-art compact"/>}
          <div><strong>{name}</strong><small>{line.quantity} × {money(line.price_paise??product?.price_paise??0)}</small><button type="button" disabled={busy} onClick={()=>product&&change(product,-line.quantity)}>Remove</button></div>
          <b>{money(line.total_paise??line.quantity*(line.price_paise??product?.price_paise??0))}</b>
        </div>}):<div className="cart-empty"><ShoppingBasket size={24}/><p>Your cart is empty. Add from the shelves or ask KIRA.</p><Link to="/voice">Talk to KIRA</Link></div>}
        {session?.pending_substitution&&<div className="market-substitute"><p><b>{session.pending_substitution.name}</b> is short on stock. Approve a real alternative:</p>{session.pending_substitution.alternatives.map(product=><button type="button" key={product.id} disabled={busy} onClick={()=>void chooseSubstitute(product.id)}><span>{product.name}<small>{money(product.price_paise)} · {product.stock} in stock</small></span><Check size={14}/></button>)}<button type="button" className="reject" disabled={busy} onClick={()=>void chooseSubstitute(null)}>Reject substitute</button></div>}
        <div className="cart-total"><span>Quoted total</span><strong>{cartLines.length?money(total):money(0)}</strong></div>
        <p className="cart-safe"><Truck size={14}/> Stock changes only after trusted confirmation.</p>
        {session?.confirmation_required&&session.confirmation_token&&<button type="button" className="market-confirm" disabled={busy||Boolean(session.pending_substitution)} onClick={()=>void confirmOrder()}><Check size={17}/> Confirm order · {money(session.cart.total_paise??total)}</button>}
        {session&&!['COMPLETED','CANCELLED'].includes(session.state)&&<button type="button" className="market-cancel" disabled={busy} onClick={()=>void cancelOrder()}>Cancel · stock unchanged</button>}
        {(session?.state==='COMPLETED'||session?.state==='CANCELLED')&&<button type="button" className="market-new" onClick={startNew}><RefreshCw size={15}/> Start a new order</button>}
        {session?.alerts.map((alert,index)=><p className="cart-alert" key={index}>{alert}</p>)}
      </div>
    </aside>

    {session?.receipt&&<div className="market-receipt"><Receipt order={session.receipt}/></div>}

    <footer className="market-foot"><span><b>KIRANA MARKET</b> · Real products, real stock, real MCP.</span><span><Link to="/voice">KIRA LIVE</Link><Link to="/merchant">Merchant console</Link></span></footer>
  </div>
}

function ProductCard({product,quantity,busy,onChange,onAlternatives,compact=false}:{product:Product;quantity:number;busy:boolean;onChange:(product:Product,delta:number)=>void;onAlternatives:(product:Product)=>void;compact?:boolean}){
  const soldOut=product.stock<=0
  const low=!soldOut&&product.stock<=product.threshold
  return <article className={'product-card'+(compact?' compact':'')+(soldOut?' sold-out':'')}>
    <button type="button" className="product-art-button" onClick={()=>!soldOut&&onChange(product,1)} aria-label={soldOut?`${product.name} is sold out`:`Add ${product.name} to cart`}><ProductArt product={product} compact={compact}/><span className={'stock-badge '+(soldOut?'out':low?'low':'in')}>{soldOut?'Sold out':low?`${product.stock} left`:'In stock'}</span></button>
    <div className="product-copy"><p>{groupFor(product.category).short}</p><h3>{product.name}</h3><small>{packSize(product.name)} · {product.stock} available</small></div>
    <div className="product-buy"><strong>{money(product.price_paise)}</strong>{soldOut?<button type="button" className="alt-button" onClick={()=>onAlternatives(product)}>Alternatives</button>:quantity>0?<div className="qty"><button type="button" disabled={busy} onClick={()=>onChange(product,-1)} aria-label={`Remove one ${product.name}`}><Minus size={14}/></button><span>{quantity}</span><button type="button" disabled={busy||quantity>=product.stock} onClick={()=>onChange(product,1)} aria-label={`Add one ${product.name}`}><Plus size={14}/></button></div>:<button type="button" className="add-button" disabled={busy} onClick={()=>onChange(product,1)}>Add</button>}</div>
  </article>
}
