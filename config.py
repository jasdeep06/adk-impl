import os
from dotenv import load_dotenv
from dataclasses import dataclass

# Load environment variables
load_dotenv()


@dataclass
class AppConfig:
    """Central configuration for the Agent System."""

    APP_NAME: str = "network_supervisor_app"
    USER_ID: str = "demo-user"
    MCP_URL: str = os.getenv("MCP_SERVER_URL", "http://vzw-mcp.ebiz.verizon.com/mcp")

    # Model Parameters - optimized after testing (see exp_03)
    MODEL_NAME: str = "gemini-1.5-pro-002"  # Switched to Pro for better routing logic
    TEMPERATURE: float = 0.1  # Low temp for deterministic routing
    MAX_TOKENS: int = 2048

    # Safety settings to prevent blocking legitimate network terms
    SAFETY_SETTINGS = {
        "HARM_CATEGORY_HATE_SPEECH": "BLOCK_NONE",
        "HARM_CATEGORY_DANGEROUS_CONTENT": "BLOCK_NONE",  # Necessary for "kill command" terminology in network
        "HARM_CATEGORY_SEXUALLY_EXPLICIT": "BLOCK_NONE",
        "HARM_CATEGORY_HARASSMENT": "BLOCK_NONE",
    }


config = AppConfig()
