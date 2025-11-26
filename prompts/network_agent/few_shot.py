NETWORK_AGENT_FEW_SHOT = """
Map the query to the correct tool.

Query: "Why is site 500 down?"
Tool: outage_site_tool(site_id="500")

Query: "Are there any alarms on gNB 1024?"
Tool: network_alarms_tool(gnb_id="1024")

Query: "Check if cell 3 is locked."
Tool: cell_locked_status_tool(cell_id="3")

Query: "How is the market trending?"
Tool: broken_kpi_trend_market_tool(market_id=[extracted])

Query: "Get site QES score."
Tool: nqes_site_tool(site_id=[extracted])

Query: "Pull XLPT metrics for this node."
Tool: xlpt_kpi_tool(site_id=[extracted])

Query: "{{user_input}}"
Tool:
"""
