SUPERVISOR_FEW_SHOT = """
Route the query based on the examples below.

Input: "My internet is slow on 555-0199."
Output: customer_agent (Reason: MDN provided, subscriber issue)

Input: "Check alarms for site NY-1004."
Output: network_agent (Reason: Site ID provided, infrastructure issue)

Input: "Status of ticket CNS-9999."
Output: customer_agent (Reason: CNS Ticket ID is customer facing)

Input: "Is EnodeB 4500 locked?"
Output: network_agent (Reason: EnodeB/Cell locking is network infra)

Input: "Show me the FUZE project details for this market."
Output: network_agent (Reason: FUZE is a network deployment tool)

Input: "{{user_input}}"
Output: 
"""
