import asyncio
import json
import os
import sys
import time
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .db import ROOT, DB_PATH, db
from .mcp_server import TOOLS

def sanitize(value):
    if isinstance(value,dict):
        return {k:('[redacted]' if any(x in k.lower() for x in ['token','secret','key','contact','preferences','customer_name']) else sanitize(v)) for k,v in value.items()}
    if isinstance(value,list): return [sanitize(v) for v in value]
    return value

class MCPHub:
    def __init__(self):
        self.sessions={}
        self.schemas={}
        self.status={name:{'status':'offline','tools':0} for name in TOOLS}
        self.queue=asyncio.Queue()

    async def start(self):
        # A single owning task enters and exits all AnyIO stdio contexts.
        self.ready=asyncio.get_running_loop().create_future()
        self.worker=asyncio.create_task(self._run())
        await self.ready

    async def _run(self):
        async with AsyncExitStack() as stack:
            try:
                for name in TOOLS:
                    env={k:v for k,v in os.environ.items() if 'SARVAM' not in k and 'API_KEY' not in k}
                    env['KIRANA_DB']=str(DB_PATH)
                    env['PYTHONUNBUFFERED']='1'
                    params=StdioServerParameters(command=sys.executable,args=['-m','backend.mcp_server',name],cwd=str(ROOT),env=env)
                    read,write=await stack.enter_async_context(stdio_client(params))
                    session=await stack.enter_async_context(ClientSession(read,write))
                    await session.initialize()
                    discovered=await session.list_tools()
                    self.sessions[name]=session
                    for tool in discovered.tools:
                        self.schemas[f'{name}__{tool.name}']={'type':'function','function':{'name':f'{name}__{tool.name}','description':tool.description or tool.name,'parameters':tool.inputSchema}}
                    if name=='billing':
                        self.schemas['billing__calculate_bill']['function']['description']='Propose the COMPLETE requested cart using product IDs and positive pack quantities. Include unavailable requested products: the application will seek substitution approval. Call as soon as items are resolved; no confirmation needed to prepare a bill. Never commits a sale.'
                    self.status[name]={'status':'connected','tools':len(discovered.tools)}
                self.ready.set_result(True)
            except Exception:
                self.ready.set_exception(RuntimeError('MCP server startup failed; inspect backend stderr'))
                return
            while True:
                job=await self.queue.get()
                if job is None: break
                name,args,session_id,future=job
                try:
                    result=await self._execute(name,args,session_id)
                    if not future.done(): future.set_result(result)
                except Exception as e:
                    if not future.done(): future.set_exception(e)
        for name in self.status: self.status[name]['status']='offline'

    async def close(self):
        await self.queue.put(None)
        await self.worker

    async def call(self,name,args,session_id=None):
        if name not in self.schemas: raise ValueError('Unknown MCP tool')
        future=asyncio.get_running_loop().create_future()
        await self.queue.put((name,args,session_id,future))
        return await future

    async def _execute(self,name,args,session_id):
        server,tool=name.split('__',1)
        start=time.perf_counter()
        status='success'
        result={}
        try:
            response=await asyncio.wait_for(self.sessions[server].call_tool(tool,args),30)
            if response.isError:
                # Tool business errors contain no provider credentials.
                detail=' '.join(c.text for c in response.content if c.type=='text')
                raise ValueError(detail[:500])
            result=response.structuredContent
            if result is None:
                result=json.loads(next(c.text for c in response.content if c.type=='text'))
            self.status[server]['status']='connected'
            return result
        except Exception as e:
            status='error'
            if not isinstance(e,ValueError): self.status[server]['status']='unavailable'
            result={'error':str(e)[:500] if isinstance(e,ValueError) else 'MCP transport failure'}
            raise ValueError(result['error']) from None
        finally:
            with db() as c:
                c.execute('INSERT INTO mcp_logs(session_id,server,tool,arguments,result,status,latency_ms) VALUES(?,?,?,?,?,?,?)',(session_id,server,tool,json.dumps(sanitize(args),ensure_ascii=False),json.dumps(sanitize(result),ensure_ascii=False),status,round((time.perf_counter()-start)*1000,2)))
