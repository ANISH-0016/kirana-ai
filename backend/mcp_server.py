"""Four independently launched FastMCP processes; stdout is reserved for JSON-RPC."""
import sys
from mcp.server.fastmcp import FastMCP
from . import services

TOOLS={
    'inventory':['search_products','check_stock','find_alternatives','get_product_details','get_low_stock','adjust_stock'],
    'billing':['calculate_bill','commit_order','get_receipt','get_recent_orders'],
    'customer':['find_customer','get_purchase_history','get_frequent_products','get_customer_preferences'],
    'supplier':['find_supplier','draft_reorder_message','get_reorder_drafts'],
}

def main():
    name=sys.argv[1]
    server=FastMCP('kirana-'+name)
    for tool in TOOLS[name]:
        server.add_tool(getattr(services,tool),name=tool,description=tool.replace('_',' '))
    server.run(transport='stdio')

if __name__=='__main__': main()
