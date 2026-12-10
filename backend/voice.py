import asyncio
import io
import json
import os
import re
import wave
from typing import Literal
from fastapi import APIRouter, UploadFile, Request
from pydantic import BaseModel, Field
from sarvamai import SarvamAI
from .agent import session, save
from .db import ROOT, rows

router=APIRouter(prefix='/api/voice')

def client():
    key=os.getenv('SARVAM_API_KEY','').strip()
    if not key: raise ValueError('Voice is not configured on the server. Add SARVAM_API_KEY to .env; text mode is still available.')
    return SarvamAI(api_subscription_key=key,timeout=45)

async def provider_call(fn):
    try: return await asyncio.wait_for(asyncio.to_thread(fn),60)
    except ValueError: raise
    except Exception as e:
        status=getattr(e,'status_code',None)
        if status==429: message='Sarvam rate limit reached. Wait a moment, then retry or use text mode.'
        elif status in (401,403): message='Sarvam rejected the server credential. Check SARVAM_API_KEY; text mode is still available.'
        elif isinstance(e,(TimeoutError,asyncio.TimeoutError)): message='Sarvam timed out. Retry, or use text mode.'
        else: message=f'Sarvam voice request failed ({status or type(e).__name__}). Retry or use text mode.'
        raise ValueError(message) from None

def spoken_reply(text,language='en-IN'):
    """Natural speech text: no paise, no raw rupee decimals, compact spacing."""
    unit={'hi-IN':'रुपये','kn-IN':'ರೂಪಾಯಿ'}.get(language,'rupees')
    text=re.sub(r'₹\s*([\d,]+)(?:\.00)?',lambda m:f"{m.group(1).replace(',','')} {unit}",text)
    text=re.sub(r'\bOrder\s*#(\d+)',r'Order \1',text)
    return re.sub(r'\s+',' ',text).strip()

def language_of(text):
    if any('\u0c80'<=c<='\u0cff' for c in text): return 'kn-IN'
    if any('\u0900'<=c<='\u097f' for c in text): return 'hi-IN'
    return 'en-IN'

def guide_context(request,s):
    """Read-only runtime facts for Product Guide mode. Never invents values."""
    from . import services
    stats=rows("SELECT server,COUNT(*) AS calls,SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS successes,ROUND(AVG(latency_ms),1) AS avg_latency_ms FROM mcp_logs GROUP BY server ORDER BY server")
    total=rows("SELECT COUNT(*) AS calls,ROUND(AVG(latency_ms),1) AS avg_latency_ms FROM mcp_logs")[0]
    latest=rows("SELECT o.id,o.total_paise,o.created_at,c.name AS customer_name FROM orders o LEFT JOIN customers c ON c.id=o.customer_id WHERE o.status='COMPLETED' ORDER BY o.id DESC LIMIT 1")
    last_order=None
    if latest:
        order=latest[0]
        order_session=rows("SELECT id FROM agent_sessions WHERE completed_order_id=?",(order['id'],))
        records=rows("SELECT server,tool,status,latency_ms,arguments,timestamp FROM mcp_logs WHERE session_id=? ORDER BY id LIMIT 20",(order_session[0]['id'],)) if order_session else []
        last_order={**services.get_receipt(order['id']),'session_id':order_session[0]['id'] if order_session else None,'execution_records':records}
    return {
        'mcp_servers':request.app.state.hub.status,
        'tools':list(request.app.state.hub.schemas),
        'tool_execution_stats':{'total':total,'by_server':stats},
        'last_completed_order':last_order,
        'session_usage':s['usage'],
        'limitations':['The static frontend is public, but the persistent SQLite/MCP backend is local-only and must run separately.','No payments, WhatsApp or external supplier messages.','One local backend worker; no authentication.'],
    }

def validate_audio(data):
    if len(data)>2_000_000: raise ValueError('Audio exceeds 2 MB limit')
    try:
        with wave.open(io.BytesIO(data),'rb') as w:
            duration=w.getnframes()/w.getframerate()
            if w.getnchannels()!=1 or w.getsampwidth()!=2 or not 8000<=w.getframerate()<=48000 or not .15<=duration<=30:
                raise ValueError('Use mono 16-bit WAV, 0.15–30 seconds')
    except (wave.Error,EOFError): raise ValueError('Invalid WAV audio') from None

async def transcribe_bytes(data):
    validate_audio(data)
    result=await provider_call(lambda:client().speech_to_text.transcribe(file=('turn.wav',data,'audio/wav'),model=os.getenv('SARVAM_STT_MODEL','saaras:v4'),language_code='unknown',mode='transcribe',request_options={'max_retries':0}))
    if not result.transcript.strip(): raise ValueError('No speech detected. Please try again.')
    return {'transcript':result.transcript,'detected_language':result.language_code}

@router.post('/transcribe')
async def transcribe(file:UploadFile):
    try: return await transcribe_bytes(await file.read(2_000_001))
    finally: await file.close()

class Speech(BaseModel):
    text:str=Field(min_length=1,max_length=2500)
    language:Literal['en-IN','hi-IN','kn-IN']='hi-IN'
    speaker:Literal['shubh','ritu','priya']='shubh'

@router.post('/synthesize')
async def synthesize(body:Speech):
    result=await provider_call(lambda:client().text_to_speech.convert(text=body.text,language_code=body.language,speaker=body.speaker,model=os.getenv('SARVAM_TTS_MODEL','bulbul:v3'),output_audio_codec='wav',speech_sample_rate=22050,pace=0.98,temperature=0.55,enable_preprocessing=True,request_options={'max_retries':0}))
    return {'audio':result.audios[0],'mime_type':'audio/wav'}

class Turn(BaseModel):
    session_id:str
    transcript:str=Field(min_length=1,max_length=2000)
    mode:Literal['commerce','guide']='commerce'
    cart_version:int|None=None
    confirmation_token:str|None=None

@router.post('/turn')
async def turn(body:Turn,request:Request):
    agent=request.app.state.agent
    s=session(body.session_id)
    if body.mode=='guide':
        knowledge=(ROOT/'PROJECT_KNOWLEDGE.md').read_text(encoding='utf-8')
        runtime=guide_context(request,s)
        system=('You are KIRA in read-only Product Guide mode for KIRANA OS. Explain only the verified repository knowledge and runtime facts below. '
                'Tool statistics, latency, receipts and execution records are real recorded values; never estimate or invent them. '
                'You cannot order, confirm, alter stock, call tools or deploy. Say so plainly if asked. '
                'Answer in the language of the question (English, Hindi, Hinglish or Kannada). Speak like a helpful shopkeeper: one to three short sentences, under 60 words. Give statistics only when the question asks for them. No Markdown, lists or emojis.\n'
                'VERIFIED KNOWLEDGE:\n'+knowledge+'\nRUNTIME FACTS:\n'+json.dumps(runtime,ensure_ascii=False,separators=(',',':')))
        result=await agent.provider.complete([{'role':'system','content':system},{'role':'user','content':body.transcript}],max_tokens=240)
        usage=result.get('usage')
        if usage:
            s['usage']=(s['usage']+[usage])[-30:]
            save(s)
        reply=result['choices'][0]['message']['content']
        return {**agent.response(s), 'reply':reply,'spoken':spoken_reply(reply,language_of(body.transcript)),'transcript':body.transcript,'guide_usage':usage}
    explicit=body.transcript.strip().lower().rstrip('.!।') in {'confirm order','yes confirm order','ऑर्डर कन्फर्म करो','हाँ ऑर्डर कन्फर्म करो','ऑर्डर पक्का करो','order confirm karo','order pakka karo','ಆರ್ಡರ್ ಕನ್ಫರ್ಮ್ ಮಾಡಿ','ಆರ್ಡರ್ ಖಚಿತಪಡಿಸಿ'}
    if explicit:
        if not body.confirmation_token or body.cart_version is None: raise ValueError('Review the current bill and use Confirm order.')
        result=await agent.confirm(body.session_id,body.cart_version,body.confirmation_token)
    else: result=await agent.chat(body.session_id,body.transcript)
    return {**result,'transcript':body.transcript,'spoken':spoken_reply(result['reply'],language_of(body.transcript))}
