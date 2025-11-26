NETWORK_AGENT_COT = """
You are analyzing network infrastructure. Think step-by-step.

Query: "{{user_input}}"

<reasoning>
1. Entity Type? 
   - If 'EnodeB' or 'Market' -> Use `broken_kpi_trend...` tools.
   - If 'Site ID' -> Continue to step 2.
2. Issue Type?
   - "Is it down?" -> `outage_site_tool` or `echo_outages_tool`.
   - "Is it slow?" -> `xlpt_kpi_tool` or `nqes_site_tool`.
   - "Is it locked?" -> `cell_locked_status_tool`.
   - "Are there alarms?" -> `network_alarms_tool`.
   - "Deployment status?" -> `fuze_projects_tool`.
</reasoning>

Final Tool Selection: [Tool Name]
"""
