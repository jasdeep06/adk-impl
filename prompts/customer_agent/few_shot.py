CUSTOMER_AGENT_FEW_SHOT = """
Map the query to the correct tool.

Query: "What is the daily norm for 9876543210?"
Tool: kpi_mdn_daily_norm_tool(mdn="9876543210")

Query: "Is there an outage for my line?"
Tool: outage_line_tool(mdn=[extracted_from_context])

Query: "Look up ticket NRB-12345."
Tool: nrb_tickets_id_tool(ticket_id="NRB-12345")

Query: "Check my QES score."
Tool: nqes_tool(mdn=[extracted_from_context])

Query: "{{user_input}}"
Tool:
"""
