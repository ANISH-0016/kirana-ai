import {useCallback,useEffect,useRef,useState} from 'react'
export const API_BASE=(import.meta.env.VITE_API_BASE_URL||'').replace(/\/$/,'')
const SESSION_KEY='kira.session.v2'

export class ApiError extends Error{
  status:number
  constructor(message:string,status=0){super(message);this.name='ApiError';this.status=status}
}

function networkMessage(){
  const target=API_BASE||window.location.origin
  return `Cannot reach the backend at ${target}. Start FastAPI on port 8000, then retry.`
}

function messageFor(status:number,data:unknown,fallback:string){
  const value=data as {error?:string;detail?:unknown}|null
  if(value?.error)return value.error
  if(typeof value?.detail==='string')return value.detail
  if(Array.isArray(value?.detail)&&value.detail.length)return value.detail.map((item)=>typeof item==='object'&&item&&'msg' in item?String((item as {msg:unknown}).msg):String(item)).join('; ')
  if(status===404)return 'The requested record was not found.'
  if(status===413)return 'That upload is too large.'
  if(status===429)return 'Too many requests. Wait a moment, then retry.'
  if(status>=500)return 'The backend hit an error. Check the server log, then retry.'
  return fallback
}

async function request<T>(path:string,init?:RequestInit,timeout=60000):Promise<T>{
  const controller=new AbortController()
  const timer=setTimeout(()=>controller.abort(),timeout)
  let response:Response
  try{
    response=await fetch(API_BASE+'/api'+path,{...init,signal:controller.signal})
  }catch(error){
    if(error instanceof DOMException&&error.name==='AbortError')throw new ApiError('The backend took too long to respond. Retry in a moment.')
    throw new ApiError(networkMessage())
  }finally{clearTimeout(timer)}
  const text=await response.text()
  let data:unknown=null
  try{data=text?JSON.parse(text):null}catch{data=text}
  if(!response.ok)throw new ApiError(messageFor(response.status,data,`Request failed (${response.status})`),response.status)
  return data as T
}

export async function api<T>(path:string,body?:unknown):Promise<T>{
  return request<T>(path,body===undefined?undefined:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
}

export function useData<T>(path:string,interval=0){
  const [data,setData]=useState<T>()
  const [error,setError]=useState('')
  const [loading,setLoading]=useState(true)
  const [nonce,setNonce]=useState(0)
  const retry=useCallback(()=>setNonce(value=>value+1),[])
  const hasData=useRef(false)
  useEffect(()=>{hasData.current=false;setData(undefined)},[path])
  useEffect(()=>{
    let active=true
    let timer:ReturnType<typeof setTimeout>
    if(!hasData.current){setLoading(true)}else{setLoading(false)}
    async function load(){
      try{
        const result=await api<T>(path)
        if(active){hasData.current=true;setData(result);setError('');setLoading(false)}
      }catch(error){
        if(active){setError(error instanceof Error?error.message:String(error));setLoading(false)}
      }finally{
        if(active&&interval)timer=setTimeout(load,interval)
      }
    }
    void load()
    return()=>{active=false;clearTimeout(timer)}
  },[path,interval,nonce])
  return {data,error,loading,retry}
}

export function saveSession(session:Session){try{sessionStorage.setItem(SESSION_KEY,JSON.stringify(session))}catch{}}
export function loadSession():Session|undefined{
  try{const raw=sessionStorage.getItem(SESSION_KEY);return raw?JSON.parse(raw) as Session:undefined}catch{return undefined}
}
export function clearSession(){try{sessionStorage.removeItem(SESSION_KEY)}catch{}}

export const money=(n:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2}).format(n/100)
export type Product={id:number;name:string;category:string;price_paise:number;stock:number;threshold:number;target:number}
export type Line={product_id:number;quantity:number;name?:string;price_paise?:number;total_paise?:number}
export type Order={id:number;customer_name?:string;total_paise:number;created_at:string;items?:Line[]}
export type Customer={id:number;name:string}
export type Draft={id:number;product_name:string;supplier_name:string;quantity:number;message:string;status:string}
export type Log={id:number;server:string;tool:string;arguments:string;result:string;status:string;latency_ms:number;timestamp:string}
export type UiAction={route:'catalogue'|'cart';view?:'catalogue'|'cart'|'low_stock'|'alternatives';query?:string;category?:string;max_price_paise?:number}
export type Session={session_id:string;customer_id:number|null;state:string;reply:string;spoken?:string;ui_action?:UiAction|null;cart:{items:Line[];total_paise:number|null};pending_substitution:null|{name:string;quantity:number;product_id?:number;alternatives:Product[]};confirmation_required:boolean;cart_version:number;confirmation_token:string|null;receipt:Order|null;alerts:string[];messages:{role:string;content:string}[]}
