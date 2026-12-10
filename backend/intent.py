"""Typed native tool-call boundary: language understanding, never business decisions."""
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal

class RequestedItem(BaseModel):
    model_config=ConfigDict(extra='forbid')
    query:str=Field(min_length=1,max_length=100,description='Product name or category in English, without quantity. For previous purchases use the referenced category, e.g. biscuit.')
    quantity:int=Field(gt=0,le=1000,description='Number of packs. Singular references mean 1. ek=1, do=2, teen=3.')
    previous_purchase:bool=Field(description='True ONLY for a completed historical purchase, not items in the current pending cart or earlier messages in this conversation. Quantity edits always use false.')

class Intent(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:Literal['replace','add','set','remove','clarify','history','cancel','browse','repeat']
    items:list[RequestedItem]=Field(max_length=8)
    language:Literal['English','Hindi','Hinglish','Kannada']
    reply:str=Field(max_length=500,description='A short clarification question only if identity or quantity is unclear. Otherwise empty.')
    ui:Literal['catalogue','cart','low_stock','alternatives']|None=Field(default=None,description='Browse target for catalogue requests: catalogue, cart, low_stock or alternatives.')
    query:str=Field(default='',max_length=100,description='Product, category or search phrase for a catalogue request.')

TOOL={'type':'function','function':{'name':'agent__interpret_order','description':'Extract the user request literally. Do not check stock, prices or ask permission to prepare a bill. Previous-purchase references are resolved by the application. Use replace for a new complete order, add/remove for changes. Include every requested item, even previous-purchase references. For navigation requests such as show biscuits or show my bill, use browse and set ui/query; do not invent items.','parameters':Intent.model_json_schema()}}

PROMPT='Extract a kirana order in English, Hindi or Hinglish using the tool. You do language understanding only; the application resolves products, history, stock and approval through MCP. Never guess IDs or prices. A singular unspecified pack means quantity 1. Use previous_purchase=true for references like the biscuit bought last time; this reference does not need clarification. Use action=clarify only for an actually missing product identity or quantity. New complete order lists use replace; incremental modifications use add/remove. Changes to an absolute quantity (make it three, change quantity to two) use set and preserve other items. Cancellation uses cancel. Questions about previous purchases use history. Repeating the previous order uses repeat with no items. Catalogue browsing uses browse with ui and query, and no items. Your reply must not claim any business action occurred.'
