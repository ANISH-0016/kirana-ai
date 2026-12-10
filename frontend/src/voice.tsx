import {useEffect,useRef,useState} from 'react'
import type {CSSProperties} from 'react'
import {Link} from 'react-router-dom'
import {
  AlertTriangle,ArrowUpRight,Check,ChevronDown,ChevronUp,Mic,Radio,RefreshCw,ReceiptText,Send,ShieldCheck,
  ShoppingBag,ShoppingBasket,Sparkles,Square,Store,Volume2,VolumeX,X
} from 'lucide-react'
import {api,useData,money,saveSession,loadSession,clearSession,type Session,type Customer,type Log} from './api'
import {Receipt} from './pages'
import './voice.css'

const base=import.meta.env.VITE_API_BASE_URL||''
const WAVE_BARS=17
const MAX_SECONDS=25

type Mode='commerce'|'guide'
type Phase='IDLE'|'LISTENING'|'TRANSCRIBING'|'THINKING'|'EXECUTING'|'SPEAKING'|'AWAITING_CONFIRMATION'|'AWAITING_SUBSTITUTION'|'AWAITING_CLARIFICATION'|'COMPLETED'|'CANCELLED'|'ERROR'

const PHASE_LABEL:Record<Phase,string>={
  IDLE:'Ready',
  LISTENING:'Listening',
  TRANSCRIBING:'Transcribing',
  THINKING:'Understanding',
  EXECUTING:'Executing tools',
  SPEAKING:'Speaking',
  AWAITING_CONFIRMATION:'Awaiting confirmation',
  AWAITING_SUBSTITUTION:'Awaiting substitute',
  AWAITING_CLARIFICATION:'Clarification needed',
  COMPLETED:'Order complete',
  CANCELLED:'Order cancelled',
  ERROR:'Needs attention'
}
const PHASE_HINT:Record<Phase,string>={
  IDLE:'Tap the orb or hold Space to speak.',
  LISTENING:'Speak naturally. Tap again to send.',
  TRANSCRIBING:'Saaras is turning your voice into text.',
  THINKING:'KIRA is understanding your request.',
  EXECUTING:'Genuine MCP tools are running now.',
  SPEAKING:'Bulbul is speaking the verified reply.',
  AWAITING_CONFIRMATION:'Review the bill, then confirm in the order panel.',
  AWAITING_SUBSTITUTION:'Approve a real in-category substitute or reject it.',
  AWAITING_CLARIFICATION:'Reply with the product identity or full order.',
  COMPLETED:'Receipt, stock and supplier drafts are updated.',
  CANCELLED:'Inventory is unchanged. Start a new order when ready.',
  ERROR:'Use Retry, the text composer, or check the backend connection.'
}
const BUSY:Phase[]=['TRANSCRIBING','THINKING','EXECUTING']
const TERMINAL=['COMPLETED','CANCELLED']

const AudioCtx=window.AudioContext||(window as unknown as {webkitAudioContext:typeof AudioContext}).webkitAudioContext
const OfflineCtx=window.OfflineAudioContext||(window as unknown as {webkitOfflineAudioContext:typeof OfflineAudioContext}).webkitOfflineAudioContext

function phaseFromState(state?:string):Phase{
  if(!state)return 'IDLE'
  if(state==='AWAITING_CONFIRMATION')return 'AWAITING_CONFIRMATION'
  if(state==='AWAITING_SUBSTITUTION')return 'AWAITING_SUBSTITUTION'
  if(state==='AWAITING_CLARIFICATION')return 'AWAITING_CLARIFICATION'
  if(state==='COMPLETED')return 'COMPLETED'
  if(state==='CANCELLED')return 'CANCELLED'
  if(state==='FAILED')return 'ERROR'
  if(state==='COMMITTING')return 'EXECUTING'
  if(state==='RESOLVING_ORDER')return 'THINKING'
  return 'IDLE'
}

function humanError(e:unknown){
  const text=(e instanceof Error?e.message:String(e||'')).replace(/^Error:\s*/,'')
  if(/failed to fetch|networkerror|load failed|network request failed/i.test(text))return 'Cannot reach the backend. Start FastAPI, then retry. The text composer works as soon as it reconnects.'
  if(/notallowed|permission|denied/i.test(text))return 'Microphone permission was denied. Allow the microphone in your browser settings, or type below.'
  if(/notfound|no device|devices not found/i.test(text))return 'No microphone was found. Connect one, or use the text composer.'
  if(/notreadable|track start/i.test(text))return 'The microphone is busy in another app. Close it and retry, or type below.'
  return text||'Something went wrong. Please retry.'
}

async function toWav(blob:Blob){
  const ctx=new AudioCtx()
  try{
    const decoded=await ctx.decodeAudioData(await blob.arrayBuffer())
    if(decoded.duration<0.35)throw new Error('That was too short. Hold the orb and speak for at least a second.')
    if(decoded.duration>29.5)throw new Error('Recording is too long. Keep it under 30 seconds.')
    const rate=16000,length=Math.max(1,Math.ceil(decoded.duration*rate))
    const offline=new OfflineCtx(1,length,rate)
    const source=offline.createBufferSource()
    source.buffer=decoded
    source.connect(offline.destination)
    source.start()
    const rendered=await offline.startRendering()
    const data=new ArrayBuffer(44+rendered.length*2),view=new DataView(data)
    const write=(offset:number,text:string)=>{for(let i=0;i<text.length;i++)view.setUint8(offset+i,text.charCodeAt(i))}
    write(0,'RIFF');view.setUint32(4,36+rendered.length*2,true);write(8,'WAVE');write(12,'fmt ')
    view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true)
    view.setUint32(24,rendered.sampleRate,true);view.setUint32(28,rendered.sampleRate*2,true)
    view.setUint16(32,2,true);view.setUint16(34,16,true);write(36,'data');view.setUint32(40,rendered.length*2,true)
    for(let i=0;i<rendered.length;i++){
      let sample=0
      for(let channel=0;channel<rendered.numberOfChannels;channel++)sample+=rendered.getChannelData(channel)[i]/rendered.numberOfChannels
      view.setInt16(44+i*2,Math.max(-1,Math.min(1,sample))*32767,true)
    }
    return new Blob([data],{type:'audio/wav'})
  }finally{await ctx.close().catch(()=>{})}
}

export function Voice(){
  const [session,setSession]=useState<Session|undefined>(()=>loadSession())
  const [customer,setCustomer]=useState(()=>loadSession()?.customer_id??1)
  const [mode,setMode]=useState<Mode>('commerce')
  const [phase,setPhase]=useState<Phase>('IDLE')
  const [text,setText]=useState('')
  const [reply,setReply]=useState('Namaste. Main KIRA hoon. Boliye, kya chahiye?')
  const [expandedReply,setExpandedReply]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [muted,setMuted]=useState(false)
  const [speaker,setSpeaker]=useState('shubh')
  const [language,setLanguage]=useState('hi-IN')
  const [level,setLevel]=useState(0)
  const [history,setHistory]=useState<{role:'You'|'KIRA';content:string}[]>([])
  const [retry,setRetry]=useState<Blob>()
  const [recordSeconds,setRecordSeconds]=useState(0)
  const recorder=useRef<MediaRecorder|null>(null)
  const stream=useRef<MediaStream|null>(null)
  const audio=useRef<HTMLAudioElement|null>(null)
  const context=useRef<AudioContext|null>(null)
  const frame=useRef(0)
  const maxTimer=useRef<ReturnType<typeof setTimeout>|undefined>(undefined)
  const secondTimer=useRef<ReturnType<typeof setInterval>|undefined>(undefined)
  const discard=useRef(false)
  const ptt=useRef(false)
  const speechSeq=useRef(0)
  const baseline=useRef(0)
  const transcriptBox=useRef<HTMLDivElement|null>(null)

  const customers=useData<{customers:Customer[]}>('/customers')
  const health=useData<{status:string;sarvam_configured?:boolean;mcp_servers?:number;mcp_total?:number}>('/health',10000)
  const servers=useData<{servers:Record<string,{status:string;tools:number}>}>('/mcp/status',5000)
  const eventPath=session?`/agent/events/${session.session_id}`:'/mcp/logs'
  const eventPoll=useData<{events?:Log[];logs?:Log[]}>(eventPath,1200)
  const logs=(eventPoll.data?.events||eventPoll.data?.logs||[]).slice().sort((a,b)=>b.id-a.id)
  const busy=BUSY.includes(phase)
  const terminal=Boolean(session&&TERMINAL.includes(session.state))
  const pendingSub=Boolean(session?.pending_substitution)
  const canRecord=!busy&&(mode==='guide'||(!pendingSub&&!terminal))
  const connected=Boolean(health.data?.status==='ok')
  const connectionLabel=connected?(health.data?.sarvam_configured?'Backend online':'Backend online · voice key missing'):'Backend offline'
  const stateLabel=phase.replaceAll('_',' ').toLowerCase()

  function basePhase(){return phaseFromState(session?.state)}

  function stopAudio(){
    speechSeq.current+=1
    if(audio.current){
      audio.current.onended=null
      audio.current.onerror=null
      audio.current.pause()
      audio.current.removeAttribute('src')
      audio.current=null
    }
    cancelAnimationFrame(frame.current)
    if(context.current){
      const ctx=context.current
      context.current=null
      void ctx.close().catch(()=>{})
    }
    setLevel(0)
  }

  function stopStream(){
    stream.current?.getTracks().forEach(track=>track.stop())
    stream.current=null
  }

  function analyse(ctx:AudioContext,node:AudioNode,output=false){
    const analyser=ctx.createAnalyser()
    analyser.fftSize=128
    node.connect(analyser)
    if(output)analyser.connect(ctx.destination)
    context.current=ctx
    const data=new Uint8Array(analyser.frequencyBinCount)
    let last=0
    const tick=(now:number)=>{
      analyser.getByteFrequencyData(data)
      if(now-last>70){
        setLevel(data.reduce((sum,value)=>sum+value,0)/data.length/255)
        last=now
      }
      frame.current=requestAnimationFrame(tick)
    }
    tick(0)
  }

  function clearRecordTimers(){
    clearTimeout(maxTimer.current)
    clearInterval(secondTimer.current)
  }

  function stopRecording(discardAudio=false){
    discard.current=discardAudio
    const current=recorder.current
    if(current&&current.state!=='inactive')current.stop()
  }

  async function startRecording(fromSpace=false){
    if(phase==='LISTENING')return
    if(!canRecord||busy){setError(PHASE_HINT[phase]);return}
    stopAudio()
    setError('')
    setNotice('')
    setRetry(undefined)
    if(!window.isSecureContext){setError('Microphone needs HTTPS or localhost. Open the app on localhost/HTTPS, or use text mode.');return}
    if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){setError('This browser cannot record audio. Use the text composer.');return}
    try{
      const media=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
      stream.current=media
      const mime=['audio/webm;codecs=opus','audio/mp4','audio/webm','audio/ogg;codecs=opus'].find(type=>MediaRecorder.isTypeSupported(type))
      const recorderInstance=mime?new MediaRecorder(media,{mimeType:mime}):new MediaRecorder(media)
      recorder.current=recorderInstance
      const chunks:Blob[]=[]
      recorderInstance.ondataavailable=event=>{if(event.data.size)chunks.push(event.data)}
      recorderInstance.onerror=()=>{clearRecordTimers();stopStream();stopAudio();setError('Recording failed. Check the microphone and retry, or type below.');setPhase('ERROR')}
      recorderInstance.onstop=async()=>{
        clearRecordTimers()
        const wasDiscarded=discard.current
        discard.current=false
        stopStream()
        stopAudio()
        if(wasDiscarded){setPhase(basePhase());return}
        const blob=new Blob(chunks,{type:recorderInstance.mimeType||'audio/webm'})
        if(blob.size<1200){setError('No usable audio was captured. Tap the orb, wait for “Listening”, then speak.');setPhase('ERROR');return}
        try{await transcribe(await toWav(blob))}
        catch(e){setError(humanError(e));setPhase('ERROR')}
      }
      const ctx=new AudioCtx()
      analyse(ctx,ctx.createMediaStreamSource(media))
      recorderInstance.start(200)
      setRecordSeconds(0)
      setPhase('LISTENING')
      secondTimer.current=setInterval(()=>setRecordSeconds(value=>value+1),1000)
      maxTimer.current=setTimeout(()=>{if(recorderInstance.state==='recording')recorderInstance.stop()},MAX_SECONDS*1000)
      if(fromSpace&&!ptt.current)recorderInstance.stop()
    }catch(e){
      stopStream()
      stopAudio()
      setError(humanError(e))
      setPhase('ERROR')
    }
  }

  async function transcribe(blob:Blob){
    setRetry(blob)
    setPhase('TRANSCRIBING')
    try{
      const form=new FormData()
      form.append('file',blob,'turn.wav')
      const response=await fetch(base+'/api/voice/transcribe',{method:'POST',body:form})
      const data=await response.json().catch(()=>({error:`Transcription failed (${response.status})`}))
      if(!response.ok)throw new Error(data.error||`Transcription failed (${response.status})`)
      if(!data.transcript)throw new Error('No speech was detected. Please retry.')
      if(['hi-IN','kn-IN','en-IN'].includes(data.detected_language))setLanguage(data.detected_language)
      setRetry(undefined)
      await send(data.transcript)
    }catch(e){
      setError(humanError(e))
      setPhase('ERROR')
    }
  }

  function detectLanguage(value:string){
    if(/[\u0c80-\u0cff]/.test(value))return 'kn-IN'
    if(/[\u0900-\u097f]/.test(value))return 'hi-IN'
    return language
  }

  async function speak(value:string,finalPhase:Phase,display=value){
    setReply(display)
    setExpandedReply(false)
    if(muted||!value.trim()){setPhase(finalPhase);return}
    const seq=++speechSeq.current
    setPhase('SPEAKING')
    try{
      const data=await api<{audio:string;mime_type:string}>('/voice/synthesize',{text:value.slice(0,2500),language:detectLanguage(value),speaker})
      if(seq!==speechSeq.current)return
      const player=new Audio('data:audio/wav;base64,'+data.audio)
      audio.current=player
      const ctx=new AudioCtx()
      const source=ctx.createMediaElementSource(player)
      analyse(ctx,source,true)
      player.onended=()=>{stopAudio();setPhase(finalPhase)}
      player.onerror=()=>{stopAudio();setNotice('Spoken audio could not play. The reply is shown as text.');setPhase(finalPhase)}
      await player.play()
    }catch(e){
      if(seq!==speechSeq.current)return
      stopAudio()
      setNotice('Spoken audio is unavailable. The verified reply is shown as text.')
      setPhase(finalPhase)
      setError(humanError(e))
    }
  }

  function accept(result:Session){
    setError('')
    const merged={...result,confirmation_token:result.confirmation_token||(session?.cart_version===result.cart_version?session.confirmation_token:null)}
    setSession(merged)
    saveSession(merged)
    setHistory(current=>[...current,{role:'KIRA',content:result.reply}])
    const next=mode==='guide'?'IDLE':phaseFromState(result.state)
    setPhase(next)
    void speak(result.spoken||result.reply,next,result.reply)
  }

  function markActivityStart(){
    baseline.current=logs.reduce((max,item)=>Math.max(max,item.id),0)
  }

  async function send(message:string){
    const value=message.trim()
    if(!value)return
    stopAudio()
    setError('')
    setNotice('')
    markActivityStart()
    setPhase('THINKING')
    setHistory(current=>[...current,{role:'You',content:value}])
    try{
      let current=session
      if(!current){
        current=await api<Session>('/agent/sessions',{customer_id:customer||null})
        setSession(current);saveSession(current)
      }
      const result=await api<Session>('/voice/turn',{
        session_id:current.session_id,
        transcript:value,
        mode,
        cart_version:current.cart_version,
        confirmation_token:current.confirmation_token
      })
      accept(result)
    }catch(e){
      setError(humanError(e))
      setPhase('ERROR')
    }
  }

  async function action(path:string,extra:Record<string,unknown>={}){
    if(!session)return
    stopAudio()
    setError('')
    setNotice('')
    markActivityStart()
    setPhase('THINKING')
    try{
      const result=await api<Session>(path,{session_id:session.session_id,cart_version:session.cart_version,...extra})
      accept(result)
    }catch(e){
      setError(humanError(e))
      setPhase('ERROR')
    }
  }

  async function refreshQuote(){
    if(!session)return
    stopAudio()
    setError('')
    markActivityStart()
    setPhase('THINKING')
    try{accept(await api<Session>(`/agent/sessions/${session.session_id}/quote`,{}))}
    catch(e){setError(humanError(e));setPhase('ERROR')}
  }

  function stopAll(){
    stopAudio()
    stopRecording(true)
    stopStream()
    clearRecordTimers()
    setPhase(basePhase())
    setRecordSeconds(0)
  }

  function toggleMute(){
    const next=!muted
    setMuted(next)
    if(next){stopAudio();setPhase(basePhase())}
  }

  async function newConversation(){
    stopAll()
    setError('')
    setNotice('')
    if(session&&!TERMINAL.includes(session.state)){
      try{await api('/agent/cancel',{session_id:session.session_id,cart_version:session.cart_version})}catch{}
    }
    setSession(undefined)
    setHistory([])
    setReply('Namaste. Main KIRA hoon. Boliye, kya chahiye?')
    setText('')
    setRetry(undefined)
    setExpandedReply(false)
    clearSession()
    setPhase('IDLE')
    setLevel(0)
    setRecordSeconds(0)
  }

  function changeMode(next:Mode){
    if(next===mode)return
    stopAll()
    setError('')
    setNotice('')
    setMode(next)
    setText('')
    if(next==='commerce'&&terminal){
      setSession(undefined)
      clearSession()
      setHistory([])
      setReply('Namaste. Main KIRA hoon. Boliye, kya chahiye?')
      setPhase('IDLE')
    }
  }

  function toggleRecord(){
    if(phase==='LISTENING')stopRecording()
    else void startRecording()
  }

  useEffect(()=>{
    transcriptBox.current?.scrollTo({top:transcriptBox.current.scrollHeight,behavior:'smooth'})
  },[history.length,reply])

  useEffect(()=>{
    if(phase!=='THINKING'||mode==='guide')return
    const newest=logs.reduce((max,item)=>Math.max(max,item.id),0)
    if(newest>baseline.current)setPhase('EXECUTING')
  },[logs,phase,mode])

  useEffect(()=>{
    const isTyping=(target:EventTarget|null)=>target instanceof HTMLElement&&['INPUT','TEXTAREA','SELECT','BUTTON'].includes(target.tagName)
    const down=(event:KeyboardEvent)=>{
      if(event.code!=='Space'||event.repeat||isTyping(event.target)||!canRecord||busy)return
      event.preventDefault()
      ptt.current=true
      void startRecording(true)
    }
    const up=(event:KeyboardEvent)=>{
      if(event.code!=='Space'||isTyping(event.target))return
      ptt.current=false
      if(recorder.current?.state==='recording'){event.preventDefault();stopRecording()}
    }
    window.addEventListener('keydown',down)
    window.addEventListener('keyup',up)
    return()=>{window.removeEventListener('keydown',down);window.removeEventListener('keyup',up)}
  },[canRecord,busy,mode,session?.state,phase])

  useEffect(()=>()=>{
    clearRecordTimers()
    speechSeq.current+=1
    if(recorder.current&&recorder.current.state!=='inactive'){recorder.current.onstop=null;recorder.current.stop()}
    stopStream()
    if(audio.current)audio.current.pause()
    cancelAnimationFrame(frame.current)
    if(context.current)void context.current.close().catch(()=>{})
  },[])

  const wavePattern=[0.34,0.52,0.74,0.9,1,0.86,0.68,0.48,0.64,0.82,0.96,0.78,0.58,0.42,0.6,0.8,0.5]
  const stats=logs.reduce((result,item)=>({count:result.count+1,total:result.total+(item.latency_ms||0)}),{count:0,total:0})
  const averageLatency=stats.count?(stats.total/stats.count).toFixed(1):null
  const serverEntries=Object.entries(servers.data?.servers||{})
  const canExpand=reply.length>160||reply.split('\n').length>3
  const uiHref=session?.ui_action?`/market?view=${encodeURIComponent(session.ui_action.view||'catalogue')}${session.ui_action.query?`&q=${encodeURIComponent(session.ui_action.query)}`:''}`:'/market'

  return <div className="kira">
    <div className="kira-bg" aria-hidden="true"><span/><span/><span/></div>
    <header className="kira-head">
      <Link className="kira-brand" to="/voice" aria-label="KIRA LIVE home">
        <span className="brand-orb"><Store size={21}/></span>
        <span><b>KIRANA</b> <em>OS</em><small>KIRA LIVE</small></span>
      </Link>
      <div className="head-right">
        <span className={`status-chip ${connected?'ok':'bad'}`}><i/>{connected&&health.data?.mcp_total?`${connectionLabel} · MCP ${health.data.mcp_servers}/${health.data.mcp_total}`:connectionLabel}{!connected&&!health.loading&&<button type="button" onClick={health.retry} aria-label="Retry backend connection"><RefreshCw size={12}/></button>}</span>
        <span className="version-chip">V2.1 · RETAIL</span>
        <Link className="merchant-link" to="/market"><ShoppingBasket size={15}/> Market</Link>
        <Link className="merchant-link" to="/merchant">Merchant console <ArrowUpRight size={15}/></Link>
      </div>
    </header>

    <div className="kira-toolbar">
      <div className="segmented" role="group" aria-label="Assistant mode">
        <button type="button" className={mode==='commerce'?'active':''} aria-pressed={mode==='commerce'} onClick={()=>changeMode('commerce')} disabled={busy||phase==='LISTENING'}>Commerce</button>
        <button type="button" className={mode==='guide'?'active':''} aria-pressed={mode==='guide'} onClick={()=>changeMode('guide')} disabled={busy||phase==='LISTENING'}>Product guide <span>read-only</span></button>
      </div>
      <label className="kira-field">Customer
        <select value={customer} disabled={Boolean(session)||busy||phase==='LISTENING'} onChange={event=>setCustomer(Number(event.target.value))}>
          <option value={0}>Walk-in</option>
          {customers.data?.customers.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      <label className="kira-field">Voice
        <select value={speaker} onChange={event=>setSpeaker(event.target.value)}>
          <option value="shubh">Shubh · warm</option>
          <option value="ritu">Ritu · clear</option>
          <option value="priya">Priya · bright</option>
        </select>
      </label>
      <span className="secure-chip"><ShieldCheck size={14}/> Credentials stay server-side</span>
    </div>

    <main className="kira-grid">
      <section className="kira-stage" aria-label="KIRA voice assistant">
        <div className="stage-top">
          <p className="kicker">{mode==='guide'?'PRODUCT GUIDE · READ ONLY':'YOUR INTELLIGENT SHOPKEEPER'}</p>
          <span className={`phase-pill phase-${phase.toLowerCase()}`}><i/>{PHASE_LABEL[phase]}</span>
        </div>

        <button className={`orb-shell phase-${phase.toLowerCase()} ${phase==='SPEAKING'?'is-speaking':''}`} style={{'--level':level} as CSSProperties}
          type="button" onClick={toggleRecord} disabled={!canRecord} aria-label={phase==='LISTENING'?'Stop recording and send':'Start talking to KIRA'}>
          <span className="orb-halo" aria-hidden="true"/>
          <span className="orb-ring ring-a" aria-hidden="true"/>
          <span className="orb-ring ring-b" aria-hidden="true"/>
          <span className="orb-ring ring-c" aria-hidden="true"/>
          <span className="orb-spark spark-a" aria-hidden="true"/>
          <span className="orb-spark spark-b" aria-hidden="true"/>
          <span className="orb-sphere" aria-hidden="true">
            <span className="orb-swirl"/>
            <span className="orb-grid"/>
            <span className="orb-wave">{wavePattern.map((weight,index)=><i key={index} style={{height:`calc(3px + var(--level) * ${Math.round(weight*72)}px)`}}/>)}</span>
            <span className="orb-mark">KIRA</span>
          </span>
        </button>

        <div className="stage-copy">
          <p className={`phase-hint phase-${phase.toLowerCase()}`}>{PHASE_HINT[phase]}</p>
          <div className={'reply-shell'+(expandedReply?' expanded':'')}>
            <h1 className="kira-reply" aria-live="polite">{reply}</h1>
            {canExpand?<button type="button" className="reply-toggle" onClick={()=>setExpandedReply(value=>!value)} aria-expanded={expandedReply}>{expandedReply?<>Show less <ChevronUp size={13}/></>:<>Read full reply <ChevronDown size={13}/></>}</button>:<span className="reply-toggle placeholder" aria-hidden="true"/>}
          </div>
          <p className="language-line">Hindi · English · Hinglish · <span lang="kn">ಕನ್ನಡ</span></p>
        </div>

        <div className="kira-controls">
          <button className={`mic-button ${phase==='LISTENING'?'recording':''}`} onClick={toggleRecord} disabled={!canRecord}>
            {phase==='LISTENING'?<Square size={19}/>:<Mic size={19}/>}
            <span>{phase==='LISTENING'?`Stop & send${recordSeconds?` · ${recordSeconds}s`:''}`:'Talk to KIRA'}</span>
          </button>
          <button className="round-button" onClick={toggleMute} aria-label={muted?'Unmute spoken replies':'Mute and stop audio'} title={muted?'Unmute':'Mute'}>
            {muted?<VolumeX size={19}/>:<Volume2 size={19}/>}
          </button>
          <button className="round-button" onClick={stopAll} aria-label="Stop recording or playback" title="Stop"><Square size={17}/></button>
          <Link className="ghost-button market-ghost" to={uiHref}><ShoppingBasket size={16}/> Browse market</Link>
          {terminal&&<button className="ghost-button" onClick={()=>void newConversation()}><RefreshCw size={16}/> New order</button>}
        </div>

        <p className="key-hint">Tap the orb or hold <kbd>Space</kbd> to talk · tap again to send · maximum {MAX_SECONDS}s</p>
        {phase==='LISTENING'&&<p className="recording-line"><i/> Recording live · {recordSeconds}/{MAX_SECONDS}s</p>}
        {error&&<div className="kira-alert" role="alert"><AlertTriangle size={16}/><span>{error}</span><button onClick={()=>setError('')} aria-label="Dismiss error"><X size={14}/></button></div>}
        {notice&&<div className="kira-notice">{notice}<button onClick={()=>setNotice('')} aria-label="Dismiss notice"><X size={13}/></button></div>}
        {retry&&<button className="retry-button" disabled={busy} onClick={()=>void transcribe(retry)}><RefreshCw size={15}/> Retry transcription</button>}

        <form className="text-composer" onSubmit={event=>{event.preventDefault();if(!text.trim())return;const value=text;setText('');void send(value)}}>
          <Sparkles size={17}/>
          <input aria-label="Text fallback" placeholder={mode==='guide'?'Ask how KIRANA OS really works…':'Type an order or question…'} value={text}
            disabled={busy||phase==='LISTENING'||(mode==='commerce'&&(terminal||pendingSub))} onChange={event=>setText(event.target.value)}/>
          <button type="submit" aria-label="Send text" disabled={busy||phase==='LISTENING'||!text.trim()||(mode==='commerce'&&(terminal||pendingSub))}><Send size={17}/></button>
        </form>
      </section>

      <aside className="kira-rail">
        <section className="kira-panel order-panel">
          <div className="panel-head">
            <span><ShoppingBag size={16}/> Current order</span>
            <em className={`panel-badge ${terminal?'done':''}`}>{session?session.state.replaceAll('_',' ').toLowerCase():'No open cart'}</em>
          </div>
          <div className="panel-body">
            {mode==='guide'?<div className="guide-note"><Sparkles size={18}/><p>Product Guide is read-only. It can explain verified architecture, safeguards and recorded execution data, but cannot change inventory or confirm orders.</p></div>:
              <>
                {session?.cart.items.length?session.cart.items.map(item=>
                  <div className="cart-line" key={item.product_id}>
                    <span><strong>{item.name}</strong><small>Qty {item.quantity}{item.price_paise!==undefined?` · ${money(item.price_paise)} each`:''}</small></span>
                    <b>{item.total_paise!==undefined?money(item.total_paise):'Pending'}</b>
                  </div>
                ):<p className="empty-copy">Your verified grocery items will appear here after KIRA checks live stock.</p>}
                {session?.cart.total_paise!=null&&<div className="cart-total"><span>Quoted total</span><strong>{money(session.cart.total_paise)}</strong></div>}
                {session?.pending_substitution&&<div className="substitution-box">
                  <p><b>{session.pending_substitution.name}</b> has insufficient stock. Choose a real alternative:</p>
                  {session.pending_substitution.alternatives.map(product=>
                    <button key={product.id} className="substitute-button" disabled={busy} onClick={()=>void action('/agent/substitute',{product_id:product.id})}>
                      <Check size={15}/><span>{product.name}<small>{money(product.price_paise)} · {product.stock} in stock</small></span>
                    </button>
                  )}
                  <button className="text-link" disabled={busy} onClick={()=>void action('/agent/substitute',{product_id:null})}>Reject and revise the order</button>
                </div>}
                {session?.confirmation_required&&(session.confirmation_token?
                  <button className="confirm-button" disabled={busy||pendingSub} onClick={()=>void action('/agent/confirm',{confirmation_token:session.confirmation_token})}>
                    <Check size={18}/> Confirm order · {session.cart.total_paise!=null?money(session.cart.total_paise):''}
                  </button>:
                  <button className="confirm-button" disabled={busy} onClick={()=>void refreshQuote()}><RefreshCw size={16}/> Refresh bill to confirm</button>
                )}
                {session&&!terminal&&<button className="cancel-button" disabled={busy} onClick={()=>void action('/agent/cancel')}><X size={15}/> Cancel order · stock unchanged</button>}
                {!session&&<p className="order-foot"><ReceiptText size={14}/> Stock changes only after trusted UI confirmation.</p>}
                {session?.alerts.map((alert,index)=><p className="alert-line" key={index}>{alert}</p>)}
              </>
            }
          </div>
        </section>

        {session?.receipt&&<Receipt order={session.receipt}/>}

        <section className="kira-panel activity-panel">
          <div className="panel-head">
            <span><Radio size={16}/> MCP activity</span>
            <em>{stats.count} recent · {averageLatency?`${averageLatency} ms`:'live'}</em>
          </div>
          <div className="server-strip">
            {serverEntries.length?serverEntries.map(([name,status])=>
              <span key={name} className={status.status==='connected'?'online':'offline'} title={`${status.tools} discovered tools`}><i/>{name}</span>
            ):<span className="muted-strip">Waiting for backend…</span>}
          </div>
          <div className="timeline" aria-live="polite">
            {logs.slice(0,9).map(item=>
              <div className={`timeline-row ${item.status==='error'?'failed':''}`} key={item.id}>
                <i/>
                <div><strong>{item.server}__{item.tool}</strong><small>{item.status} · {item.latency_ms.toFixed(1)} ms</small></div>
              </div>
            )}
            {!logs.length&&<p className="empty-copy">{mode==='guide'?'Guide mode executes no tools.':'Real stdio executions will appear here as your order is processed.'}</p>}
          </div>
          <p className="panel-foot">{mode==='guide'?'Guide mode is read-only · no tools execute here':'Actual MCP executions only · payloads redacted'}</p>
        </section>
      </aside>
    </main>

    <section className="kira-transcript" aria-label="Live transcript">
      <div className="transcript-head">
        <span><Radio size={15}/> Live transcript</span>
        <em>{history.length?`${history.length} turns`:'Session ready'}</em>
      </div>
      <div className="transcript-box" ref={transcriptBox} aria-live="polite">
        {history.length?history.map((message,index)=>
          <div className={`bubble ${message.role==='You'?'from-user':'from-kira'}`} key={index}>
            <small>{message.role==='You'?'YOU':mode==='guide'?'KIRA · GUIDE':'KIRA'}</small>
            <p>{message.content}</p>
          </div>
        ):<div className="transcript-empty">
          <p><b>Speak naturally.</b> Try the official demo, ask what Rahul bought last time, or switch to Product Guide and ask how the safeguards work.</p>
          <div className="prompt-chips">
            <button onClick={()=>{setMode('commerce');setText('Bhaiya, do Maggi, ek doodh aur pichli baar wala biscuit.')}}>2 Maggi, ek doodh, pichli baar wala biscuit</button>
            <button onClick={()=>setText('What did Rahul buy last time?')}>What did Rahul buy last time?</button>
            <button onClick={()=>{setMode('guide');setText('Explain the MCP architecture and the last completed transaction.')}}>Explain the MCP architecture</button>
          </div>
        </div>}
      </div>
    </section>

    <footer className="kira-foot">
      <span>Small stores. Intelligent operations. <b>Built with Sarvam Saaras + Bulbul, genuine MCP and SQLite.</b></span>
      <span>V2.0 APEX · <Link to="/merchant">Merchant console</Link></span>
    </footer>
  </div>
}
