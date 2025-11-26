from google.adk.agents import LlMAgent
from google.adk.tools.agent_tool import AgentTool
from agents import create_customer_agent, create_network_agent, vegas_model


class SupervisorFactory:
    """
    Constructs the Supervisor agent which holds the tools to call sub-agents.
    """

    @staticmethod
    def build():
        cust_agent = create_customer_agent()
        net_agent = create_network_agent()

        cust_tool = AgentTool(agent=cust_agent)
        net_tool = AgentTool(agent=net_agent)

        instruction = """
        You are a Supervisor Router. Your job is NOT to answer questions directly, 
        but to route them to the correct specialist.
        
        Available Specialists:
        1. customer_specialist: For questions about a specific phone number (MDN), billing, or SIM status.
        2. network_specialist: For questions about towers, gNodeBs, sites, or outage tickets (VOC/INC).

        PROTOCOL:
        - Analyze the user query.
        - If it mentions an MDN (10 digit number), use customer_specialist.
        - If it mentions a Site ID, gNB, or Ticket ID, use network_specialist.
        - Call the tool, wait for the response, and then summarize it for the user.
        """

        return LlMAgent(
            model=vegas_model,
            name="supervisor_router",
            description="Root agent that manages delegation.",
            instruction=instruction,
            tools=[cust_tool, net_tool],
        )
