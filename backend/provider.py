import asyncio
import os
from dotenv import load_dotenv
from sarvamai import SarvamAI
from .db import ROOT

class SarvamProvider:
    async def complete(self,messages,tools=None,max_tokens=512):
        load_dotenv(ROOT / '.env', override=True)
        key=os.getenv('SARVAM_API_KEY','').strip()
        if not key: raise ValueError('Set SARVAM_API_KEY in the local .env file to enable the agent.')
        def request():
            client=SarvamAI(api_subscription_key=key,timeout=45)
            kwargs={'model':os.getenv('SARVAM_MODEL','sarvam-105b'),'messages':messages,'max_tokens':max_tokens,'temperature':0,'reasoning_effort':'none','request_options':{'max_retries':0}}
            if tools:
                kwargs['tools']=tools
                kwargs['tool_choice']='required'
            return client.chat.completions_v2(**kwargs).model_dump(exclude_none=True)
        for attempt in range(2):
            try: return await asyncio.to_thread(request)
            except Exception as e:
                status=getattr(e,'status_code',None)
                if attempt==0 and (status in (429,500,502,503,504) or isinstance(e,TimeoutError)):
                    await asyncio.sleep(0.5)
                    continue
                raise ValueError(f'Sarvam request failed ({status or type(e).__name__}). Check local configuration or retry.') from None
