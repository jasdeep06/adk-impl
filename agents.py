from google.adk.agents import LlMAgent
from pyvegas.google_adk.models import VegasGoogleAdkModel
from config import config
from mcp_manager import ToolFactory

# Initialize shared model
vegas_model = VegasGoogleAdkModel(
    usecase_name="genie_wireless",
    context_name="pro_context_v2",
    temperature=config.TEMPERATURE,
    max_output_tokens=config.MAX_TOKENS,
)


def create_customer_agent() -> LlMAgent:
    """Specialist agent for MDN and Account inquiries."""
    return LlMAgent(
        model=vegas_model,
        name="customer_specialist",
        description="Specialist for retrieving customer data, plan details, and MDN status.",
        instruction=(
            "You are a Customer Support Specialist. "
            "Your scope is strictly limited to subscriber data (MDN, SIM, Billing). "
            "Use the `networkgenie_mdn_tools` to fetch data. "
            "If the user asks about physical towers or outages, decline the request."
        ),
        tools=[ToolFactory.get_customer_tools()],
    )


def create_network_agent() -> LlMAgent:
    """Specialist agent for Infrastructure and Tower inquiries."""
    return LlMAgent(
        model=vegas_model,
        name="network_specialist",
        description="Specialist for network infrastructure, gNodeBs, towers, and outages.",
        instruction=(
            "You are a Network Infrastructure Engineer. "
            "Your scope is limited to physical sites, cells, and ticket/outage correlation. "
            "Use `networkgenie_site_tools` for resolution. "
            "Provide technical details like gNodeB IDs and cell references."
        ),
        tools=[ToolFactory.get_network_tools()],
    )
