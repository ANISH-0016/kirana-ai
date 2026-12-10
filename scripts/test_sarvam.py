"""Live connectivity check. Never prints credentials or full provider exceptions."""
import asyncio
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.provider import SarvamProvider
from backend.db import seed
from backend.mcp_client import MCPHub

async def main():
    provider=SarvamProvider()
    result=await provider.complete([{'role':'user','content':'Reply with Namaste.'}],max_tokens=32)
    print(result['choices'][0]['message'].get('content',''))
    if result.get('usage'): print(json.dumps(result['usage']))
    seed()
    hub=MCPHub()
    await hub.start()
    try:
        name='inventory__search_products'
        result=await provider.complete([{'role':'user','content':'Use inventory__search_products to look up doodh. Do not answer without calling the tool.'}],[hub.schemas[name]],max_tokens=128)
        calls=result['choices'][0]['message'].get('tool_calls',[])
        if not calls or calls[0]['function']['name']!=name: raise ValueError('Native tool calling did not return the required tool')
        actual=await hub.call(name,json.loads(calls[0]['function']['arguments']))
        if not actual['products']: raise ValueError('Real MCP search returned no products')
        print('Native tool call executed through real MCP:',name)
        if result.get('usage'): print(json.dumps(result['usage']))
    finally: await hub.close()

if __name__=='__main__':
    try: asyncio.run(main())
    except ValueError as e:
        print(str(e));sys.exit(1)
