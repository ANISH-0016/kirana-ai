import React from 'react'
import ReactDOM from 'react-dom/client'
import {BrowserRouter,NavLink,Routes,Route,Link} from 'react-router-dom'
import {Store,LayoutDashboard,Sparkles,Package,ReceiptText,Users,Truck,Activity,ArrowUpRight,RefreshCw,ShoppingBasket} from 'lucide-react'
import {Dashboard,Inventory,Orders,Customers,Suppliers,Observatory} from './pages'
import {Workspace} from './workspace'
import './style.css'
import {Voice} from './voice'
import {Market} from './market'
import {useData} from './api'
import {useLocation} from 'react-router-dom'

const nav=[['/merchant','Overview',LayoutDashboard],['/agent','AI workspace',Sparkles],['/inventory','Inventory',Package],['/orders','Orders',ReceiptText],['/customers','Customer memory',Users],['/suppliers','Supplier drafts',Truck],['/observatory','MCP observatory',Activity]] as const

function BackendStatus(){
  const health=useData<{status:string;sarvam_configured?:boolean;mcp_servers?:number;mcp_total?:number}>('/health',15000)
  const online=health.data?.status==='ok'
  return <span className={'backend-status '+(online?'online':'offline')} role="status" aria-live="polite">
    <i/>{online?`Backend online${health.data?.mcp_total?` · ${health.data.mcp_servers}/${health.data.mcp_total} MCP`:''}`:health.loading?'Checking backend…':'Backend offline'}
    {!online&&!health.loading&&<button type="button" onClick={health.retry} aria-label="Retry backend connection"><RefreshCw size={13}/></button>}
  </span>
}

function App(){
  const location=useLocation()
  if(location.pathname==='/'||location.pathname==='/voice')return <Voice/>
  if(location.pathname==='/market')return <Market/>
  return <div className="shell"><aside className="sidebar"><Link className="brand" to="/"><span className="brand-icon"><Store size={23}/></span><span>KIRANA <b>OS</b><small>STORE OPERATING SYSTEM</small></span></Link><p className="nav-label">YOUR STORE</p><nav>{nav.map(([path,label,Icon])=><NavLink key={path} end={path==='/merchant'} to={path}><Icon size={18}/>{label}</NavLink>)}<NavLink to="/market"><ShoppingBasket size={18}/>Customer market</NavLink></nav><div className="sidebar-bottom"><span className="dot"/> LOCAL WORKSPACE<p>Small Stores.<br/>Intelligent Operations.</p><small>V2.1 · Synthetic demo data</small></div></aside><main><header className="topbar"><span><span className="dot"/> Kirana store <span className="muted">/ Operations</span></span><div className="topbar-actions"><BackendStatus/><Link to="/market">Browse market <ArrowUpRight size={15}/></Link><Link to="/voice">Launch KIRA Voice <ArrowUpRight size={15}/></Link></div></header><div className="content"><Routes><Route path="/merchant" element={<Dashboard/>}/><Route path="/agent" element={<Workspace/>}/><Route path="/inventory" element={<Inventory/>}/><Route path="/orders" element={<Orders/>}/><Route path="/customers" element={<Customers/>}/><Route path="/suppliers" element={<Suppliers/>}/><Route path="/observatory" element={<Observatory/>}/><Route path="*" element={<p>Page not found. <Link to="/">Return to overview</Link></p>}/></Routes></div></main></div>
}
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><BrowserRouter><App/></BrowserRouter></React.StrictMode>)

