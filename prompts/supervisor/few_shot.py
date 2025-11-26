PROMPT_STRATEGY_03 = """
Role: Telecom Router.
Task: Map input text to the correct Agent and Argument.

AGENTS:
- [CUSTOMER]: Input must be MDN (10 digits) or Ticket ID (VOC...).
- [NETWORK]: Input must be gNB (Integer), Site ID, or PCI/TAC.

EXAMPLES:

Input: "My internet is slow on 9876543210."
Output: [CUSTOMER] args={"mdn": "9876543210"}

Input: "Check alarm status for gNB 1024."
Output: [NETWORK] args={"gnb_id": "1024"}

Input: "Ticket VOC-2024-999 is pending."
Output: [CUSTOMER] args={"ticket_id": "VOC-2024-999"}

Input: "What is the neighbor list for cell 55?"
Output: [NETWORK] args={"cell_id": "55"}

Input: "Analyze throughput for site NY-500."
Output: [NETWORK] args={"site_id": "NY-500"}

Input: "{{user_input}}"
Output: 
"""
