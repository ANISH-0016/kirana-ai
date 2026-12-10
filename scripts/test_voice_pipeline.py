"""Live voice-ordering pipeline: Bulbul synthesized speech -> Saaras STT -> agent -> real MCP.

The generated clip is labelled synthetic test audio. Uses an isolated database.
"""
import asyncio
import base64
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
temp = tempfile.TemporaryDirectory(prefix='kirana-voice-pipeline-')
os.environ['KIRANA_DB'] = str(Path(temp.name) / 'voice.db')

from backend.agent import Agent
from backend.db import rows, seed
from backend.mcp_client import MCPHub
from backend.voice import Speech, synthesize, transcribe_bytes


async def main():
    seed()
    hub = MCPHub()
    await hub.start()
    try:
        agent = Agent(hub)
        spoken = 'भैया, दो मैगी, एक दूध और पिछली बार वाला बिस्किट।'
        audio = await synthesize(Speech(text=spoken, language='hi-IN'))
        transcript = await transcribe_bytes(base64.b64decode(audio['audio']))
        print('Saaras transcript:', transcript['transcript'])
        assert transcript['transcript'].strip()
        session = agent.create(1)
        result = await agent.chat(session['session_id'], transcript['transcript'])
        print('Agent state:', result['state'])
        print('Agent reply:', result['reply'])
        assert result['state'] == 'AWAITING_SUBSTITUTION', result['reply']
        assert result['pending_substitution']['name'] == 'Good Day'
        approved = await agent.substitute(result['session_id'], result['cart_version'], 4)
        print('Approved total:', approved['cart']['total_paise'])
        assert approved['cart']['total_paise'] == 6600
        assert [row['stock'] for row in rows('SELECT stock FROM products WHERE id IN (1,2,4) ORDER BY id')] == [6, 15, 25]
        print('VOICE PIPELINE PASSED: speech -> Saaras -> agent -> real MCP -> ₹66 quote; stock unchanged before confirmation.')
        print('TTS bytes:', len(base64.b64decode(audio['audio'])))
    finally:
        await hub.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    finally:
        temp.cleanup()
