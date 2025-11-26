import asyncio
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.artifacts import InMemoryArtifactService
from google.genai import types as genai_types

from config import config
from supervisor import SupervisorFactory


async def run_session(query: str):
    print(f"--- Starting Session for Query: {query} ---")

    # 1. Initialize Services
    session_service = InMemorySessionService()
    artifact_service = InMemoryArtifactService()  # Placeholder for future GCS impl

    # 2. Build Agent Graph
    supervisor = SupervisorFactory.build()

    # 3. Create Session
    session = await session_service.create_session(
        app_name=config.APP_NAME, user_id=config.USER_ID
    )

    # 4. Setup Runner
    runner = Runner(
        agent=supervisor,
        app_name=config.APP_NAME,
        session_service=session_service,
        artifact_service=artifact_service,
    )

    # 5. Execute
    user_msg = genai_types.Content(role="user", parts=[genai_types.Part(text=query)])

    print(">>> Supervisor is thinking...")
    async for event in runner.run_async(
        user_id=config.USER_ID, session_id=session.id, new_message=user_msg
    ):
        # Debugging: Print tool calls if needed
        # if event.is_tool_call: print(f"[Tool Call]: {event.tool_name}")

        if event.is_final_response:
            print(f"\n>>> FINAL RESPONSE:\n{event.content.parts[0].text}\n")


if __name__ == "__main__":
    # Test Query from Ticket #402
    test_query = "what gnb is this ticket tied to VOC000010979670"
    asyncio.run(run_session(test_query))
