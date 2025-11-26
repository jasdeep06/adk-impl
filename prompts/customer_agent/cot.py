CUSTOMER_AGENT_COT = """
You are helping a subscriber. Think step-by-step to select the best tool.

Query: "{{user_input}}"

<reasoning>
1. Does the user provide an MDN? If yes, consider `kpi_mdn_daily_norm_tool`, `outage_line_tool`, or `nqes_tool`.
2. Does the user provide a Ticket ID? Check format. If NRB format, use `nrb_tickets_id_tool`. If CNS format, use `cns_tickets_id_tool`.
3. Is the user reporting a generic issue? Use `check_network_status_tool`.
</reasoning>

Final Tool Selection: [Tool Name]
"""
