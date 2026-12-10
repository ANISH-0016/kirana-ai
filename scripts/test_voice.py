"""Real provider audio round-trip; generated speech is a labelled synthetic test input."""
import sys,asyncio,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.voice import synthesize,transcribe_bytes,Speech
from backend.provider import SarvamProvider
async def main():
    for language,text in [('en-IN','Two Maggi and one milk please.'),('hi-IN','दो मैगी और एक दूध चाहिए।'),('kn-IN','ಎರಡು ಮ್ಯಾಗಿ ಮತ್ತು ಒಂದು ಹಾಲು ಬೇಕು.')]:
        audio=await synthesize(Speech(text=text,language=language))
        result=await transcribe_bytes(base64.b64decode(audio['audio']))
        print(language,result)
        reply=await SarvamProvider().complete([{'role':'user','content':'Briefly acknowledge this grocery request in its language: '+result['transcript']}],max_tokens=64)
        speech=await synthesize(Speech(text=reply['choices'][0]['message']['content'],language=language))
        assert len(base64.b64decode(speech['audio']))>44
        print('Real STT → LLM → TTS passed; usage:',reply.get('usage'))
if __name__=='__main__':asyncio.run(main())
